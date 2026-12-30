;;; eca-chat.el --- A fake ECA chat for the goatbetween's live tests  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Stands in for ECA in the throwaway Emacs daemon of the live tests:
;; no ECA server, no model.  It defines only what
;; bagatelle--eca-herdr-beads-goatbetween.el uses of ECA to find, create,
;; poll, prompt, stop, close and reopen a chat, and provides `eca-chat' so that file's
;; `(require 'eca-chat)' loads it.  The tests drive it through
;; emacsclient with the `fake-eca-' functions.
;;
;; As ECA's server does, it keeps a chat whose buffer is killed, once
;; the chat had a prompt: the requests chat/list and chat/open of
;; `eca-api-request-sync' list and reopen it, with its title and
;; prompts, and chat/update renames it.  Chat ids are UUIDs, as ECA's.
;; tests/live/test_fake_eca.py checks these requests against a real ECA
;; server.  Unlike that server, chat/list leaves out the chats whose
;; buffer is live.

;;; Code:

(require 'cl-lib)
(require 'json)
(require 'seq)

(cl-defstruct fake-eca-session
  "A fake ECA session: its workspace folders and its chat buffers."
  folders chats last)

(defvar eca--sessions nil
  "The fake sessions, an alist of (ID . SESSION) as ECA keeps them.")

(defvar-local eca-chat--id nil "The chat's id.")
(defvar-local eca-chat--title nil "The chat's title, as the server names it.")
(defvar-local eca-chat--custom-title nil "The chat's title, as the user names it.")
(defvar-local eca-chat--chat-loading nil "Whether the chat is in a turn.")
(defvar-local eca-chat--queued-prompt nil "The text to send when the turn ends.")
(defvar-local eca-chat--pending-questions nil "The questions the turn waits on.")
(defvar-local fake-eca-stops 0 "How many times this chat's turn was stopped.")
(defvar eca-chat-finished-hook nil "Run in the chat buffer when a turn ends.")
(defvar-local fake-eca-status 'idle
  "What `eca-chat-status' answers for this chat when it is not in a turn.")
(defvar-local fake-eca-prompts nil "The prompts sent to this chat, newest first.")

(defvar fake-eca--count 0 "How many chats were made, for their ids and buffer names.")

(defvar fake-eca--saved nil
  "The chats whose buffer was killed, as the server keeps them.
An alist of (ID SESSION TITLE PROMPTS).")

(defvar fake-eca-slow nil
  "When non-nil, the server never answers chat/open.")

(defvar fake-eca-shown 0 "How many times `eca-chat-open' showed a chat.")

(defvar eca-api-response-timeout 10 "The max time to wait for eca responses.")

(defun eca-vals (map)
  "Return the values of the alist MAP."
  (mapcar #'cdr map))

(defun eca--session-workspace-folders (session)
  "Return the workspace folders of SESSION."
  (fake-eca-session-folders session))

(defun eca-chat-buffers (session)
  "Return the live chat buffers of SESSION."
  (seq-filter #'buffer-live-p (fake-eca-session-chats session)))

(defun eca-chat-title ()
  "Return the current chat's title."
  (or eca-chat--custom-title eca-chat--title "Empty chat"))

(defun eca-chat-status (buffer)
  "Return the status of chat BUFFER: running while in a turn."
  (if (buffer-local-value 'eca-chat--chat-loading buffer)
      'running
    (buffer-local-value 'fake-eca-status buffer)))

(defun eca-session ()
  "Return the session of the current chat."
  (seq-find (lambda (session) (memq (current-buffer) (fake-eca-session-chats session)))
            (eca-vals eca--sessions)))

(defun eca-chat--send-prompt (_session prompt)
  "Send PROMPT to the current chat: a turn starts."
  (push prompt fake-eca-prompts)
  (setq eca-chat--chat-loading t))

(defun eca-chat--prompt-field-start-point ()
  "Return nil: a fake chat has no prompt field, so no draft to keep."
  nil)

(defun eca-chat--queue-prompt (prompt)
  "Queue PROMPT, after any queued already, for when the turn ends."
  (setq eca-chat--queued-prompt (if eca-chat--queued-prompt
                                    (concat eca-chat--queued-prompt "\n" prompt)
                                  prompt)))

(defun eca-chat--stop-prompt (_session)
  "Stop the current chat's turn.  ECA's ends when the server says so; this one at once."
  (cl-incf fake-eca-stops)
  (setq eca-chat--chat-loading nil eca-chat--pending-questions nil))

(defun fake-eca--save ()
  "Keep the current chat on the server, as ECA's does when its buffer dies.
As ECA's server, it knows only a chat that had a prompt, or a title of
its own (`fake-eca-add-chat' stands for a chat that had both)."
  (when (or fake-eca-prompts eca-chat--title)
    (push (list eca-chat--id (eca-session) eca-chat--title fake-eca-prompts)
          fake-eca--saved)))

(defun fake-eca--chat-buffer (session chat-id)
  "Make a chat buffer for CHAT-ID in SESSION, its last chat; return it."
  (let ((buffer (generate-new-buffer
                 (format "<eca-chat:fake:%d>" (cl-incf fake-eca--count)))))
    (with-current-buffer buffer
      (setq eca-chat--id (or chat-id
                             (format "00000000-0000-4000-8000-%012d" fake-eca--count)))
      (add-hook 'kill-buffer-hook #'fake-eca--save nil t))
    (setf (fake-eca-session-chats session)
          (append (fake-eca-session-chats session) (list buffer)))
    (setf (fake-eca-session-last session) buffer)))

(defun eca-chat--new-chat (session)
  "Make a new, empty chat in SESSION, its last chat."
  (fake-eca--chat-buffer session nil))

(defun eca-chat-open (_session)
  "Show the last chat: count it."
  (cl-incf fake-eca-shown))

(defun eca-chat--begin-opening (_session _chat-id)
  "Note that a chat is opening: nothing to do here.")

(defun eca-chat--finish-opening (_session _chat-id)
  "Note that a chat is open: nothing to do here.")

(cl-defun eca-api-request-sync (session &key method params)
  "Answer METHOD with PARAMS as ECA's server would for SESSION.
chat/list lists the saved chats; chat/open reopens one, its history
arriving before the answer, or never answers when `fake-eca-slow'.
chat/update renames a chat, but, as ECA's server does, says nothing
and does nothing for a chat that has had no prompt yet."
  (pcase method
    ("chat/update"
     (let ((buffer (fake-eca--buffer (plist-get params :chatId))))
       (when (and buffer (buffer-local-value 'fake-eca-prompts buffer))
         (with-current-buffer buffer
           (setq eca-chat--title (plist-get params :title)))))
     (list))
    ("chat/list"
     (list :chats (vconcat
                   (mapcar (lambda (saved) (list :id (nth 0 saved) :title (nth 2 saved)))
                           (seq-filter (lambda (saved) (eq (nth 1 saved) session))
                                       fake-eca--saved)))))
    ("chat/open"
     (if fake-eca-slow
         (progn (sleep-for eca-api-response-timeout)
                (error "Timeout while waiting for response.  Method: %s" method))
       (let* ((chat-id (plist-get params :chatId))
              (saved (assoc chat-id fake-eca--saved)))
         (if (not saved)
             (list :found nil)
           (setq fake-eca--saved (delq saved fake-eca--saved))
           (with-current-buffer (fake-eca--chat-buffer session chat-id)
             (setq eca-chat--title (nth 2 saved) fake-eca-prompts (nth 3 saved)))
           (list :found t :title (nth 2 saved))))))
    (_ (error "The fake ECA server has no method %s" method))))

(cl-defun eca-api-request-async (session &key method params success-callback)
  "Answer METHOD with PARAMS as SESSION's server would, to SUCCESS-CALLBACK."
  (funcall success-callback
           (eca-api-request-sync session :method method :params params)))

(defun eca-chat--handle-open-response (session _from-buffer chat-id response)
  "Show the chat CHAT-ID that SESSION's server reopened with RESPONSE; return it."
  (unless (plist-get response :found)
    (user-error "Server could not open chat %s" chat-id))
  (eca-chat-open session)
  (fake-eca--buffer chat-id))

(defun eca-chat--get-last-buffer (session)
  "Return the last chat buffer of SESSION."
  (fake-eca-session-last session))

;;;; Test controls

(defun fake-eca-add-session (folder)
  "Add a session whose workspace is FOLDER."
  (push (cons (length eca--sessions) (make-fake-eca-session :folders (list folder)))
        eca--sessions)
  nil)

(defun fake-eca-add-chat (title)
  "Add a chat titled TITLE to the first session; return its id."
  (let* ((session (cdar (last eca--sessions)))
         (buffer (eca-chat--new-chat session)))
    (with-current-buffer buffer
      (setq eca-chat--title title)
      eca-chat--id)))

(defun fake-eca--buffer (chat-id)
  "Return the live buffer of the chat CHAT-ID."
  (seq-find (lambda (buffer) (equal (buffer-local-value 'eca-chat--id buffer) chat-id))
            (mapcan #'eca-chat-buffers (eca-vals eca--sessions))))

(defun fake-eca-set-status (chat-id status)
  "Make STATUS, a symbol, the status of the chat CHAT-ID."
  (with-current-buffer (fake-eca--buffer chat-id)
    (setq fake-eca-status status))
  nil)

(defun fake-eca-finish (chat-id)
  "End the turn of the chat CHAT-ID as ECA does.
Send its queued prompt, if any, then run `eca-chat-finished-hook'."
  (with-current-buffer (fake-eca--buffer chat-id)
    (setq eca-chat--chat-loading nil)
    (when eca-chat--queued-prompt
      (eca-chat--send-prompt (eca-session) eca-chat--queued-prompt)
      (setq eca-chat--queued-prompt nil))
    (run-hooks 'eca-chat-finished-hook))
  nil)

(defun fake-eca-prompts (chat-id)
  "Return the prompts sent to the chat CHAT-ID, oldest first, as base64 JSON."
  (base64-encode-string
   (encode-coding-string
    (json-encode (vconcat (reverse (buffer-local-value 'fake-eca-prompts
                                                       (fake-eca--buffer chat-id)))))
    'utf-8)
   t))

(defun fake-eca-titles ()
  "Return the titles of the live chats, as one string joined by |."
  (mapconcat (lambda (buffer) (with-current-buffer buffer (eca-chat-title)))
             (mapcan (lambda (s) (eca-chat-buffers s)) (eca-vals eca--sessions))
             "|"))

(defun fake-eca-kill (chat-id)
  "Kill the buffer of the chat CHAT-ID."
  (kill-buffer (fake-eca--buffer chat-id))
  nil)

(provide 'eca-chat)
;;; eca-chat.el ends here
