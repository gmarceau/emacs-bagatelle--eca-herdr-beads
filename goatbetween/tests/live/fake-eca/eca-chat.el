;;; eca-chat.el --- A fake ECA chat for the goatbetween's live tests  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Stands in for ECA in the throwaway Emacs daemon of the live tests:
;; no ECA server, no model.  It defines only what
;; bagatelle--eca-herdr-beads-eca-herdr.el uses of ECA to find, create
;; and poll a chat, and provides `eca-chat' so that file's
;; `(require 'eca-chat)' loads it.  The tests drive it through
;; emacsclient with the `fake-eca-' functions.

;;; Code:

(require 'cl-lib)
(require 'seq)

(cl-defstruct fake-eca-session
  "A fake ECA session: its workspace folders and its chat buffers."
  folders chats last)

(defvar eca--sessions nil
  "The fake sessions, an alist of (ID . SESSION) as ECA keeps them.")

(defvar-local eca-chat--id nil "The chat's id.")
(defvar-local eca-chat--title nil "The chat's title, as the server names it.")
(defvar-local eca-chat--custom-title nil "The chat's title, as the user names it.")
(defvar-local fake-eca-status 'idle
  "What `eca-chat-status' answers for this chat.")

(defvar fake-eca--count 0 "How many chats were made, for their ids and buffer names.")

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
  "Return the status of chat BUFFER."
  (buffer-local-value 'fake-eca-status buffer))

(defun eca-chat--new-chat (session)
  "Make a new, empty chat in SESSION, its last chat."
  (let ((buffer (generate-new-buffer
                 (format "<eca-chat:fake:%d>" (cl-incf fake-eca--count)))))
    (with-current-buffer buffer
      (setq eca-chat--id (format "fake-chat-%d" fake-eca--count)))
    (setf (fake-eca-session-chats session)
          (append (fake-eca-session-chats session) (list buffer)))
    (setf (fake-eca-session-last session) buffer)))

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
  "Return the buffer of the chat CHAT-ID."
  (seq-find (lambda (buffer) (equal (buffer-local-value 'eca-chat--id buffer) chat-id))
            (mapcan (lambda (s) (copy-sequence (fake-eca-session-chats s)))
                    (eca-vals eca--sessions))))

(defun fake-eca-set-status (chat-id status)
  "Make STATUS, a symbol, the status of the chat CHAT-ID."
  (with-current-buffer (fake-eca--buffer chat-id)
    (setq fake-eca-status status))
  nil)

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
