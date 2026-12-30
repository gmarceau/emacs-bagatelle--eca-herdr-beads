;;; bagatelle--eca-herdr-beads-goatbetween.el --- The Emacs side of the goatbetween  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau

;; Author: Guillaume Marceau
;; URL: https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads

;; This program is free software; you can redistribute it and/or modify
;; it under the terms of the GNU General Public License as published by
;; the Free Software Foundation, either version 3 of the License, or
;; (at your option) any later version.

;; This program is distributed in the hope that it will be useful,
;; but WITHOUT ANY WARRANTY; without even the implied warranty of
;; MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
;; GNU General Public License for more details.

;; You should have received a copy of the GNU General Public License
;; along with this program.  If not, see <https://www.gnu.org/licenses/>.

;;; Commentary:

;; The Emacs side of the goatbetween (goatbetween/ in this repo), the
;; herdr tab that stands for an ECA chat, so that agents in ECA and
;; in herdr tabs can run, talk to and wait on each other with `hc'.
;; specs/goatbetween.allium says what a goatbetween must do.
;;
;; The goatbetween calls these functions through emacsclient.  It
;; calls `gm/bagatelle-goatbetween-open-limit' and
;; `gm/bagatelle-goatbetween-attach' once, to find or create its chat,
;; then `gm/bagatelle-goatbetween-status' about once a second, and
;; `gm/bagatelle-goatbetween-submit' for each text `hc send' types into
;; its herdr tab.  Esc or Ctrl-C there (`hc interrupt') calls
;; `gm/bagatelle-goatbetween-stop', and a hangup (`hc kill') calls
;; `gm/bagatelle-goatbetween-close'.
;; The chat's own `hc' commands go out as its herdr tab through
;; the ECA module in goatbetween/eca-module/, not through this file.
;;
;; ECA is not required at load time: the entry points load it.

;;; Code:

(require 'cl-lib)
(require 'json)
(require 'seq)
(require 'subr-x)

(defgroup gm/bagatelle-goatbetween nil
  "ECA chats as herdr-core terminals."
  :group 'tools
  :prefix "gm/bagatelle-goatbetween-")

(defcustom gm/bagatelle-goatbetween-display-chats nil
  "Whether a chat the goatbetween creates or reopens is shown in a window."
  :type 'boolean)

(defcustom gm/bagatelle-goatbetween-open-timeout 10
  "How many seconds to wait for ECA's server to list or open a saved chat.
Reopening a chat whose buffer is closed asks the server, while the
goatbetween waits in emacsclient: past this, the attach fails with an
error instead of leaving Emacs waiting."
  :type 'number)

(defvar gm/bagatelle-goatbetween-orphan-delay 2
  "Seconds after an attach to look again whether its goatbetween is gone.
`hc kill' sends SIGKILL about a second after the hangup, so a
goatbetween killed while its attach ends may die just after Emacs
looked: see `gm/bagatelle-goatbetween--attached'.")

(defvar-local gm/bagatelle-goatbetween--pid nil
  "The pid of the goatbetween that attached to this chat last, or nil.")

(defvar-local gm/bagatelle-goatbetween--turns 0
  "How many turns this chat finished since a goatbetween attached to it.")

(defvar-local gm/bagatelle-goatbetween--untold-title nil
  "The title this new chat was given, until ECA's server is told it.")

(defvar-local gm/bagatelle-goatbetween--queued-text nil
  "Non-nil while ECA holds text a goatbetween queued in this chat.
ECA sends it when the turn ends, and that send must leave the
person's draft alone too: see `gm/bagatelle-goatbetween--send-queued'.")

;; These are ECA's; the ones whose names have a double hyphen are
;; internal to ECA.
(defvar eca--sessions)
(defvar eca-chat--id)
(defvar eca-chat--chat-loading)
(defvar eca-chat--pending-questions)
(defvar eca-chat-finished-hook)
(declare-function eca-session "eca-util" ())
(declare-function eca-vals "eca-util" (map))
(declare-function eca--session-workspace-folders "eca-util" (session))
(declare-function eca--session-models "eca-util" (session))
(declare-function eca--session-chat-agents "eca-util" (session))
(declare-function eca--session-chat-default-model "eca-util" (session))
(declare-function eca--session-chat-default-agent "eca-util" (session))
(defvar eca-chat--selected-model)
(defvar eca-chat--selected-agent)
(declare-function eca-chat-title "eca-chat" ())
(declare-function eca-chat--new-chat "eca-chat" (session))
(declare-function eca-chat--get-last-buffer "eca-chat" (session))
(declare-function eca-chat--send-prompt "eca-chat" (session prompt))
(declare-function eca-chat--queue-prompt "eca-chat" (prompt))
(declare-function eca-chat--prompt-field-start-point "eca-chat" ())
(declare-function eca-chat--stop-prompt "eca-chat" (session))
(declare-function eca-chat-buffers "eca-chat" (session))
(declare-function eca-chat-status "eca-chat" (buffer))
(declare-function eca-chat--invalidate-tab-line-cache "eca-chat" (&optional session))
(declare-function eca-chat--notify-status-changed "eca-chat" (session))
(defvar eca-chat--custom-title)
(defvar eca-chat--title)
(defvar eca-api-response-timeout)
(declare-function eca-api-request-sync "eca-api" (session &rest args))
(declare-function eca-api-request-async "eca-api" (session &rest args))
(declare-function eca-chat--begin-opening "eca-chat" (session chat-id))
(declare-function eca-chat--finish-opening "eca-chat" (session chat-id))
(declare-function eca-chat--handle-open-response "eca-chat"
                  (session from-buffer chat-id response))
(declare-function eca-chat-open "eca-chat" (session))

(defun gm/bagatelle-goatbetween--require-eca ()
  "Load ECA's chat, or signal an error saying it is missing."
  (unless (require 'eca-chat nil t)
    (error "ECA is not installed")))

(defun gm/bagatelle-goatbetween--dir-holds-p (folder cwd)
  "Return non-nil when FOLDER is CWD or one of its parents.
The paths are compared whole folder names at a time, so /w/foo does
not hold /w/foobar."
  (string-prefix-p (file-name-as-directory (expand-file-name folder))
                   (file-name-as-directory (expand-file-name cwd))))

(defun gm/bagatelle-goatbetween--session-for (cwd)
  "Return the ECA session whose workspace holds CWD.
Signal an error when no ECA session runs, or when none holds CWD: a
chat in another session would work in the wrong project."
  (let ((sessions (or (eca-vals eca--sessions)
                      (error "No running ECA session"))))
    (or (seq-find (lambda (session)
                    (seq-some (lambda (folder)
                                (gm/bagatelle-goatbetween--dir-holds-p folder cwd))
                              (eca--session-workspace-folders session)))
                  sessions)
        (error "No ECA session holds %s; the sessions hold: %s"
               cwd
               (mapconcat (lambda (session)
                            (string-join (eca--session-workspace-folders session) " "))
                          sessions " ")))))

(defun gm/bagatelle-goatbetween--sessions-for (cwd)
  "Return the running ECA sessions, those whose workspace holds CWD first."
  (let ((sessions (eca-vals eca--sessions)))
    (cl-stable-sort (copy-sequence sessions) #'>
                    :key (lambda (session)
                           (if (seq-some (lambda (folder)
                                           (gm/bagatelle-goatbetween--dir-holds-p folder cwd))
                                         (eca--session-workspace-folders session))
                               1 0)))))

(defun gm/bagatelle-goatbetween--open-chat (session)
  "Open a new chat in ECA SESSION and return its buffer.
Show it only when `gm/bagatelle-goatbetween-display-chats' is non-nil."
  (let ((display-buffer-overriding-action
         (unless gm/bagatelle-goatbetween-display-chats
           '(display-buffer-no-window (allow-no-window . t)))))
    (eca-chat--new-chat session))
  (let ((buffer (eca-chat--get-last-buffer session)))
    (unless (buffer-live-p buffer)
      (error "The new chat buffer did not open"))
    buffer))

(defun gm/bagatelle-goatbetween--keeping-draft (send)
  "Call SEND with the current chat's prompt field empty, then refill it.
ECA's sends take the @contexts of whatever the person is typing in
the prompt field, then clear it.  Set that draft aside so that the
text goes out alone, then put it back with its text properties (the
contexts) and the place of point in it, in the buffer and in each
window showing it, even when SEND signals an error.  Return what SEND
returns."
  (let* ((start (eca-chat--prompt-field-start-point))
         (draft (and start (< start (point-max))
                     (buffer-substring start (point-max)))))
    (if (not draft)
        (funcall send)
      (let ((offsets
             (lambda (pos) (and (>= pos start) (- pos start))))
            here windows)
        (setq here (funcall offsets (point)))
        (dolist (window (get-buffer-window-list nil nil t))
          (push (cons window (funcall offsets (window-point window))) windows))
        (let ((inhibit-read-only t))
          (delete-region start (point-max)))
        (unwind-protect
            (funcall send)
          (when (eca-chat--prompt-field-start-point)
            (let ((inhibit-read-only t))
              (save-excursion
                (goto-char (point-max))
                (insert draft)))
            (let ((draft-start (- (point-max) (length draft))))
              (when here (goto-char (+ draft-start here)))
              (pcase-dolist (`(,window . ,offset) windows)
                (when (and offset (window-live-p window))
                  (set-window-point window (+ draft-start offset)))))))))))

(defun gm/bagatelle-goatbetween--submit-text (buffer text)
  "Send TEXT as the next prompt of chat BUFFER; return non-nil if queued.
While the chat is busy, ECA queues the text and sends it when the
turn ends; texts queued together go out as one prompt.  Either way
the person's draft in the prompt field stays there, and its @contexts
do not go out with TEXT."
  (with-current-buffer buffer
    (let ((queued (and eca-chat--chat-loading t)))
      (gm/bagatelle-goatbetween--keeping-draft
       (lambda ()
         (if queued
             (eca-chat--queue-prompt text)
           (eca-chat--send-prompt (eca-session) text))))
      (when queued
        (setq-local gm/bagatelle-goatbetween--queued-text t))
      queued)))

(defun gm/bagatelle-goatbetween--send-queued (orig &rest args)
  "Call ORIG with ARGS, keeping the draft if a goatbetween queued text.
This is around advice on `eca-chat--send-queued-prompt', which ECA
calls in a chat when a turn ends.  In a chat where no goatbetween
queued text, it changes nothing."
  (if (not gm/bagatelle-goatbetween--queued-text)
      (apply orig args)
    (setq-local gm/bagatelle-goatbetween--queued-text nil)
    (gm/bagatelle-goatbetween--keeping-draft (lambda () (apply orig args)))))

(with-eval-after-load 'eca-chat
  (advice-add 'eca-chat--send-queued-prompt :around
              #'gm/bagatelle-goatbetween--send-queued))

;;;; Goatbetween entry points (called by the goatbetween program)

;; The goatbetween (goatbetween/ in this repo) is the herdr tab of
;; an ECA chat.  It calls these through emacsclient about once a second.
;; Each returns its JSON result base64-encoded: emacsclient prints the
;; string readably, and base64 survives that untouched.

(defun gm/bagatelle-goatbetween--b64-json (obj)
  "Return OBJ as JSON, UTF-8 encoded then base64-encoded on one line."
  (base64-encode-string (encode-coding-string (json-encode obj) 'utf-8) t))

(defmacro gm/bagatelle-goatbetween--b64-result (&rest body)
  "Run BODY and return what it returns, or its error, as base64 JSON.
An error becomes the object {\"error\": MESSAGE}."
  (declare (indent 0) (debug t))
  `(gm/bagatelle-goatbetween--b64-json
    (condition-case err
        (progn ,@body)
      (error (list :error (error-message-string err))))))

(defun gm/bagatelle-goatbetween--chat-buffers ()
  "Return the live chat buffers of every ECA session."
  (mapcan (lambda (session) (copy-sequence (eca-chat-buffers session)))
          (eca-vals eca--sessions)))

(defun gm/bagatelle-goatbetween--chat-title (buffer)
  "Return the title of chat BUFFER, without text properties."
  (with-current-buffer buffer
    (substring-no-properties (eca-chat-title))))

(defun gm/bagatelle-goatbetween--titled-p (buffer)
  "Return non-nil when chat BUFFER has a title of its own.
ECA shows a placeholder title for an untitled chat; no title matches it."
  (with-current-buffer buffer
    (or (bound-and-true-p eca-chat--custom-title)
        (bound-and-true-p eca-chat--title))))

(defun gm/bagatelle-goatbetween--chat-by-id (chat-id)
  "Return the live chat buffer whose id is CHAT-ID, or nil."
  (seq-find (lambda (buffer)
              (equal (buffer-local-value 'eca-chat--id buffer) chat-id))
            (gm/bagatelle-goatbetween--chat-buffers)))

(defun gm/bagatelle-goatbetween--given-p (choice)
  "Return non-nil when CHOICE, a model or agent name, is given: not nil or empty."
  (not (member choice '(nil ""))))

(defun gm/bagatelle-goatbetween--close-to (choice choices)
  "Return what to show of the list CHOICES for a CHOICE not in it.
All of a short list (10 or fewer); else up to 10 names holding CHOICE,
case ignored, else the 5 nearest by edit distance, with how many there
are in all.  As hcs's `close_to'."
  (if (<= (length choices) 10)
      (mapconcat #'identity choices ", ")
    (let* ((holding (seq-take (seq-filter (lambda (name)
                                            (string-search (downcase choice) (downcase name)))
                                          choices)
                              10))
           (close (or holding
                      (seq-take (seq-sort-by (lambda (name) (string-distance choice name))
                                             #'< choices)
                                5))))
      (format "%s (closest of %d)" (mapconcat #'identity close ", ") (length choices)))))

(defun gm/bagatelle-goatbetween--check-choice (what choice choices)
  "Signal an error unless CHOICE is one of CHOICES.
WHAT names them in the message, which shows the closest of CHOICES."
  (let ((choices (append choices nil)))
    (unless (member choice choices)
      (error "No ECA %s %s; this session has: %s" what choice
             (gm/bagatelle-goatbetween--close-to choice choices)))))

(defun gm/bagatelle-goatbetween--new-chat (title cwd &optional model agent)
  "Create a chat titled TITLE and return its buffer.
It goes in the ECA session whose workspace holds CWD; with no such
session, signal an error.  With TITLE nil, ECA titles the chat itself.
The chat uses MODEL and AGENT, each a name the session offers; nil or
empty is the session's default.  Signal an error, before any chat is
made, when the session offers no such model or agent."
  (let ((session (gm/bagatelle-goatbetween--session-for cwd)))
    (when (gm/bagatelle-goatbetween--given-p model)
      (gm/bagatelle-goatbetween--check-choice "model" model (eca--session-models session)))
    (when (gm/bagatelle-goatbetween--given-p agent)
      (gm/bagatelle-goatbetween--check-choice "agent" agent (eca--session-chat-agents session)))
    (with-current-buffer (gm/bagatelle-goatbetween--open-chat session)
      ;; The chat sends its model and agent with each prompt.
      (when (gm/bagatelle-goatbetween--given-p model)
        (setq-local eca-chat--selected-model model))
      (when (gm/bagatelle-goatbetween--given-p agent)
        (setq-local eca-chat--selected-agent agent))
      (when title
        (setq-local eca-chat--custom-title title)
        ;; As `eca-chat-rename' does, so that ECA's tab line (its Emacs
        ;; tabs) and eca-workspaces show the title.  Both are private to ECA.
        (when (fboundp 'eca-chat--invalidate-tab-line-cache)
          (eca-chat--invalidate-tab-line-cache session))
        (when (fboundp 'eca-chat--notify-status-changed)
          (eca-chat--notify-status-changed session))
        ;; ECA's server learns of a chat at its first prompt, and drops a
        ;; chat/update before that without a word: tell it the title once
        ;; a turn has ended.
        (setq-local gm/bagatelle-goatbetween--untold-title title)
        (add-hook 'eca-chat-finished-hook #'gm/bagatelle-goatbetween--tell-title nil t))
      (current-buffer))))

;;;###autoload
(defun gm/bagatelle-goatbetween-chats-in (directory)
  "Return the live ECA chats of the sessions whose workspace holds DIRECTORY.
Each is a list of its id, its title and the time its buffer was last
shown (else now), newest first: the shape herdr.el's harness
`:sessions' function answers, so that resuming the goatbetween harness
offers them.  Answer nil when ECA is not loaded or runs no session."
  (when (bound-and-true-p eca--sessions)
    (let ((chats
           (mapcan
            (lambda (session)
              (when (seq-some (lambda (folder)
                                (gm/bagatelle-goatbetween--dir-holds-p folder directory))
                              (eca--session-workspace-folders session))
                (mapcar (lambda (buffer)
                          (list (buffer-local-value 'eca-chat--id buffer)
                                (gm/bagatelle-goatbetween--chat-title buffer)
                                (or (buffer-local-value 'buffer-display-time buffer)
                                    (current-time))))
                        (seq-filter #'buffer-live-p (eca-chat-buffers session)))))
            (eca-vals eca--sessions))))
      (sort chats (lambda (a b) (time-less-p (nth 2 b) (nth 2 a)))))))

(defun gm/bagatelle-goatbetween--title-told ()
  "Stop telling ECA's server the title this chat was given."
  (setq-local gm/bagatelle-goatbetween--untold-title nil)
  (remove-hook 'eca-chat-finished-hook #'gm/bagatelle-goatbetween--tell-title t))

(defun gm/bagatelle-goatbetween--tell-title (&rest _)
  "Tell ECA's server the title this new chat was given, as `eca-chat-rename' does.
Run when a turn of the chat ends, so that the server knows the chat;
until it answers, every turn's end tells it again.  A chat renamed
since then keeps its new title.  ECA runs this in its process filter,
so do not wait for the answer."
  (if (not (equal eca-chat--custom-title gm/bagatelle-goatbetween--untold-title))
      (gm/bagatelle-goatbetween--title-told)
    (let ((buffer (current-buffer)))
      (eca-api-request-async
       (eca-session)
       :method "chat/update"
       :params (list :chatId eca-chat--id :title gm/bagatelle-goatbetween--untold-title)
       :success-callback (lambda (_answer)
                           (when (buffer-live-p buffer)
                             (with-current-buffer buffer
                               (gm/bagatelle-goatbetween--title-told))))))))

(defun gm/bagatelle-goatbetween--count-turn (&rest _)
  "Count one finished turn of this chat, for its goatbetween."
  (cl-incf gm/bagatelle-goatbetween--turns))

(defun gm/bagatelle-goatbetween--id-p (chat)
  "Return non-nil when CHAT looks like an ECA chat id.
That is a UUID, or 64 hex digits as ECA's own subagent chats have."
  (let ((case-fold-search t))
    (string-match-p
     (concat "\\`\\(?:[0-9a-f]\\{8\\}\\(?:-[0-9a-f]\\{4\\}\\)\\{3\\}-[0-9a-f]\\{12\\}"
             "\\|[0-9a-f]\\{64\\}\\)\\'")
     chat)))

(defun gm/bagatelle-goatbetween--server-request (session method params)
  "Send METHOD with PARAMS to ECA SESSION's server; return its answer.
Wait at most `gm/bagatelle-goatbetween-open-timeout' seconds; signal
an error naming the server's folders and METHOD when the server fails
or does not answer."
  (let ((eca-api-response-timeout gm/bagatelle-goatbetween-open-timeout))
    (condition-case err
        (eca-api-request-sync session :method method :params params)
      (error
       (error "The ECA server of %s failed %s (waiting at most %ss): %s"
              (string-join (eca--session-workspace-folders session) " ")
              method gm/bagatelle-goatbetween-open-timeout
              (error-message-string err))))))

(defun gm/bagatelle-goatbetween--saved-chats (session)
  "Return the chats ECA SESSION's server keeps, open or not, as plists.
Each is the server's plist for it, :id, :title, :updatedAt and the
rest, after :session SESSION."
  (mapcar (lambda (saved) (append (list :session session) saved))
          (plist-get (gm/bagatelle-goatbetween--server-request session "chat/list" nil)
                     :chats)))

(defun gm/bagatelle-goatbetween-saved-chats-in (directory)
  "Return the chats kept by the ECA servers whose workspace holds DIRECTORY.
Each is a list of its id, its title and the time it was last updated
\(else made), newest first, as `gm/bagatelle-goatbetween-chats-in'
answers.  A server lists its open chats too, and leaves out ECA's own
subagent chats.  A server keeps only the chats of its own workspace, so
only the sessions that hold DIRECTORY are asked, each waited for at most
`gm/bagatelle-goatbetween-open-timeout' seconds.  One that fails or does
not answer in time is a `user-error' that names it: a shorter list would
look complete.  Answer nil when ECA is not loaded or runs no session."
  (when (bound-and-true-p eca--sessions)
    (let ((chats
           (mapcan
            (lambda (session)
              (when (seq-some (lambda (folder)
                                (gm/bagatelle-goatbetween--dir-holds-p folder directory))
                              (eca--session-workspace-folders session))
                (mapcar (lambda (saved)
                          (let ((millis (or (plist-get saved :updatedAt)
                                            (plist-get saved :createdAt)
                                            0)))
                            (list (plist-get saved :id) (plist-get saved :title)
                                  (seconds-to-time (/ millis 1000.0)))))
                        (condition-case err
                            (gm/bagatelle-goatbetween--saved-chats session)
                          (error (user-error "%s" (error-message-string err)))))))
            (eca-vals eca--sessions))))
      (sort (seq-filter #'car chats)
            (lambda (a b) (time-less-p (nth 2 b) (nth 2 a)))))))

(defun gm/bagatelle-goatbetween--reopen-by-id (chat-id cwd)
  "Reopen the saved chat CHAT-ID from the ECA server that keeps it.
Ask the sessions whose workspace holds CWD first, then the others.
A server that fails does not end the search, but when no server
keeps the chat, the error names the servers that failed."
  (let* ((failures nil)
         (session
          (seq-find (lambda (session)
                      (condition-case err
                          (seq-find (lambda (saved) (equal (plist-get saved :id) chat-id))
                                    (gm/bagatelle-goatbetween--saved-chats session))
                        (error (push (error-message-string err) failures) nil)))
                    (gm/bagatelle-goatbetween--sessions-for cwd))))
    (unless session
      (error "No live or saved ECA chat has the id %s%s" chat-id
             (if failures
                 (concat "; but " (string-join (nreverse failures) "; "))
               "")))
    (gm/bagatelle-goatbetween--reopen-chat session chat-id)))

(defun gm/bagatelle-goatbetween--same-title-p (a b)
  "Return non-nil when the chat titles A and B differ at most by case.
A title that is not a string, such as an untitled chat's, matches none."
  (and (stringp a) (stringp b) (string-equal-ignore-case a b)))

(defun gm/bagatelle-goatbetween--find-by-title (title cwd)
  "Return the buffer of the one chat, open or saved, titled TITLE.
Titles that differ only by case are the same title.  A saved chat is
reopened.  An untitled chat has no title, whatever placeholder ECA
shows for it.  When no chat has TITLE, create one titled TITLE, as
typed, in the session whose workspace holds CWD.  Every server is
asked for its saved chats: signal an error when one fails, since its
answer could have made the title taken or ambiguous, or when several
chats have TITLE."
  (let* ((open (seq-filter
                (lambda (buffer)
                  (and (gm/bagatelle-goatbetween--titled-p buffer)
                       (gm/bagatelle-goatbetween--same-title-p
                        (gm/bagatelle-goatbetween--chat-title buffer) title)))
                (gm/bagatelle-goatbetween--chat-buffers)))
         (open-ids (mapcar (lambda (buffer) (buffer-local-value 'eca-chat--id buffer))
                           (gm/bagatelle-goatbetween--chat-buffers)))
         ;; A server lists its open chats too: those are the buffers.
         (saved (seq-filter
                 (lambda (saved)
                   (and (gm/bagatelle-goatbetween--same-title-p
                         (plist-get saved :title) title)
                        (not (member (plist-get saved :id) open-ids))))
                 (mapcan #'gm/bagatelle-goatbetween--saved-chats
                         (gm/bagatelle-goatbetween--sessions-for cwd))))
         (ids (append (mapcar (lambda (buffer) (buffer-local-value 'eca-chat--id buffer))
                              open)
                      (mapcar (lambda (saved) (plist-get saved :id)) saved))))
    (cond
     ((cdr ids)
      (error "%d chats are titled %S: %s; name one by its id"
             (length ids) title (string-join ids ", ")))
     (open (car open))
     (saved (gm/bagatelle-goatbetween--reopen-chat (plist-get (car saved) :session)
                                                 (plist-get (car saved) :id)))
     (t (gm/bagatelle-goatbetween--new-chat title cwd)))))

(defun gm/bagatelle-goatbetween--reopen-chat (session chat-id)
  "Reopen the saved chat CHAT-ID of ECA SESSION; return its new buffer.
This is what `eca-chat-resume' does once a chat is picked, but it
waits for the server's answer, at most
`gm/bagatelle-goatbetween-open-timeout' seconds, and shows the chat only
when `gm/bagatelle-goatbetween-display-chats' is non-nil.  The server
sends the chat's history before its answer."
  (eca-chat--begin-opening session chat-id)
  (let ((response
         (unwind-protect
             (gm/bagatelle-goatbetween--server-request
              session "chat/open"
              (append (list :chatId chat-id)
                      (when (bound-and-true-p eca-chat-history-page-size)
                        (list :limit eca-chat-history-page-size))))
           (eca-chat--finish-opening session chat-id)))
        (show (symbol-function 'eca-chat-open)))
    (cl-letf (((symbol-function 'eca-chat-open)
               (lambda (session)
                 (when gm/bagatelle-goatbetween-display-chats
                   (funcall show session)))))
      (eca-chat--handle-open-response session nil chat-id response))))

(defun gm/bagatelle-goatbetween--find-or-create-chat (chat cwd)
  "Return the buffer of the chat whose id or title is CHAT.
A live chat with the id CHAT is used as it is.  When CHAT has the
form of a chat id, reopen that chat from the ECA server that keeps
it, asking first the sessions whose workspace holds CWD, or signal
an error.  Else CHAT is a title: see
`gm/bagatelle-goatbetween--find-by-title'."
  (or (gm/bagatelle-goatbetween--chat-by-id chat)
      (if (gm/bagatelle-goatbetween--id-p chat)
          (gm/bagatelle-goatbetween--reopen-by-id chat cwd)
        (gm/bagatelle-goatbetween--find-by-title chat cwd))))

(defun gm/bagatelle-goatbetween--pid-alive-p (pid)
  "Return non-nil when the process PID runs (a zombie does not)."
  (let ((attributes (process-attributes pid)))
    (and attributes (not (equal (alist-get 'state attributes) "Z")))))

(defun gm/bagatelle-goatbetween--close-if-orphaned (buffer pid)
  "Close chat BUFFER when the goatbetween PID is gone; return non-nil if closed.
A chat that another goatbetween attached to since is left alone.
Say in *Messages* which chat was closed, and why."
  (when (and (buffer-live-p buffer)
             (eql (buffer-local-value 'gm/bagatelle-goatbetween--pid buffer) pid)
             (not (gm/bagatelle-goatbetween--pid-alive-p pid)))
    (let ((title (gm/bagatelle-goatbetween--chat-title buffer)))
      (gm/bagatelle-goatbetween--close-chat buffer)
      (message "eca-herdr: closed chat \"%s\": its goatbetween (pid %d) is gone, killed before it got the chat"
               title pid))
    t))

(defun gm/bagatelle-goatbetween--attached (open pid)
  "Hand chat buffer OPEN, which OPEN opens, to the goatbetween PID; return its id.
OPEN is a function that returns the chat's buffer.  Count the chat's
finished turns from now on, and return its id as a plist.

A goatbetween killed (`hc kill') while it waits here is gone before
the answer comes, and would leave the chat open with no herdr tab:
when the chat was not open before and the process PID no longer runs,
close the chat and signal an error.  Look again
`gm/bagatelle-goatbetween-orphan-delay' seconds later, for a goatbetween
killed just after, unless another goatbetween attached to the chat
meanwhile.  A chat that was open before stays open.  PID is
a string of digits."
  (let* ((before (gm/bagatelle-goatbetween--chat-buffers))
         (buffer (funcall open))
         (pid (string-to-number pid)))
    (with-current-buffer buffer
      (setq gm/bagatelle-goatbetween--pid pid)
      (add-hook 'eca-chat-finished-hook #'gm/bagatelle-goatbetween--count-turn nil t))
    (unless (memq buffer before)
      (when (gm/bagatelle-goatbetween--close-if-orphaned buffer pid)
        (error "The goatbetween (pid %d) is gone: closed the chat it opened" pid))
      (run-at-time gm/bagatelle-goatbetween-orphan-delay nil
                   #'gm/bagatelle-goatbetween--close-if-orphaned buffer pid))
    (list :chat_id (buffer-local-value 'eca-chat--id buffer))))

;;;###autoload
(defun gm/bagatelle-goatbetween-attach (chat cwd pid)
  "Find the chat whose id or title is CHAT, or create it; return its id.
A chat id or title whose buffer is closed is reopened from ECA's
server; an id no live or saved chat has is an error, and so is a
title that several chats have.  A new chat goes in the
ECA session whose workspace holds CWD, an error when none does,
and gets CHAT as its title.  PID is the goatbetween's process id, as
a string: a chat this opens for a goatbetween that is gone is closed
again (see `gm/bagatelle-goatbetween--attached').  Return base64 JSON:
{\"chat_id\"}, or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (gm/bagatelle-goatbetween--attached
     (lambda () (gm/bagatelle-goatbetween--find-or-create-chat chat cwd)) pid)))

;;;###autoload
(defun gm/bagatelle-goatbetween-open-limit ()
  "Return how many seconds an attach may wait on ECA's servers.
To find a chat, `gm/bagatelle-goatbetween-attach' asks
every running ECA session's server for its saved chats, then may
reopen one, each request waiting at most
`gm/bagatelle-goatbetween-open-timeout' seconds.  The goatbetween waits
that long for an attach on top of its usual limit, past which it
takes Emacs for hung.  Return base64 JSON: {\"seconds\"}, or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (list :seconds (* gm/bagatelle-goatbetween-open-timeout
                      (1+ (length (eca-vals eca--sessions)))))))

;;;###autoload
(defun gm/bagatelle-goatbetween-create (cwd pid &optional model agent)
  "Create a new chat, untitled, and return its id.
It goes in the ECA session whose workspace holds CWD, an error when
none does; ECA titles it from its first prompt.  This is the
chat of a goatbetween started with --new, as the subagent-eca
template does.  PID is the goatbetween's process id, as for
`gm/bagatelle-goatbetween-attach'.  MODEL and AGENT, when
given and not empty, are the chat's model and agent: an error, and no
chat, when the session offers no such one.  Return base64 JSON:
{\"chat_id\"}, or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (gm/bagatelle-goatbetween--attached
     (lambda () (gm/bagatelle-goatbetween--new-chat nil cwd model agent)) pid)))

;;;###autoload
(defun gm/bagatelle-goatbetween-choices (cwd)
  "Return the models and agents a new chat for CWD can have.
They are those of the ECA session whose workspace holds CWD, an error
when none does, as its server last announced them.  Return base64
JSON: {\"models\", \"agents\", \"model\", \"agent\"}, the last two the
session's defaults (null when it has none), or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (let ((session (gm/bagatelle-goatbetween--session-for cwd)))
      (list :models (vconcat (eca--session-models session))
            :agents (vconcat (eca--session-chat-agents session))
            :model (eca--session-chat-default-model session)
            :agent (eca--session-chat-default-agent session)))))

;;;###autoload
(defun gm/bagatelle-goatbetween-status (chat-id)
  "Return the state of the chat whose id is CHAT-ID, as base64 JSON.
The object is {\"live\": false} once the chat buffer is gone, else
{\"live\": true, \"title\", \"status\", \"turns\"}, status being the
name of what `eca-chat-status' returns (idle, running, stopping,
waiting-approval or waiting-answer) and turns how many turns the chat
finished since the goatbetween attached."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (if-let* ((buffer (gm/bagatelle-goatbetween--chat-by-id chat-id)))
        (list :live t
              :title (gm/bagatelle-goatbetween--chat-title buffer)
              :status (symbol-name (eca-chat-status buffer))
              :turns (buffer-local-value 'gm/bagatelle-goatbetween--turns buffer))
      (list :live json-false))))

;;;###autoload
(defun gm/bagatelle-goatbetween-submit (chat-id text)
  "Send TEXT as the next prompt of the chat whose id is CHAT-ID.
TEXT is UTF-8 then base64, so any text survives emacsclient's
command line; it goes to the chat unchanged.  While the chat is busy
ECA queues it.  Return base64 JSON: {\"queued\"}, or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (let ((buffer (or (gm/bagatelle-goatbetween--chat-by-id chat-id)
                      (error "No live chat %s" chat-id)))
          (text (decode-coding-string (base64-decode-string text) 'utf-8)))
      (list :queued (if (gm/bagatelle-goatbetween--submit-text buffer text)
                        t
                      json-false)))))

(defun gm/bagatelle-goatbetween--close-chat (buffer)
  "Stop chat BUFFER's turn and kill BUFFER, as a person killing it would.
ECA keeps the chat on its server, where it can be resumed."
  ;; A stop that fails (ECA's server gone, say) must not keep the
  ;; buffer alive: the herdr tab is ending either way.
  (with-demoted-errors "eca-herdr: stop before close: %S"
    (gm/bagatelle-goatbetween--stop-turn buffer))
  ;; ECA's kill hook tidies the session (drops the chat, moves windows
  ;; to a sibling chat) only for a kill a person asked for, which it
  ;; tells by `this-command'.  No query may stop it: one would wait in
  ;; the daemon's minibuffer, unseen.
  (let ((this-command #'kill-buffer)
        (kill-buffer-query-functions nil))
    (kill-buffer buffer)))

(defun gm/bagatelle-goatbetween--stop-turn (buffer)
  "Stop the running turn of chat BUFFER, as `eca-chat-stop-prompt' does.
Return non-nil when there was a turn to stop: ECA stops a turn that
is loading or waits on questions, and cancels those questions."
  (with-current-buffer buffer
    (when (or (eq eca-chat--chat-loading t) eca-chat--pending-questions)
      (eca-chat--stop-prompt (eca-session))
      t)))

;;;###autoload
(defun gm/bagatelle-goatbetween-stop (chat-id)
  "Stop the running turn of the chat whose id is CHAT-ID.
This is what Esc or Ctrl-C in the chat's goatbetween does, so
`hc interrupt' on that herdr tab stops the chat.  Return base64 JSON:
{\"stopped\"}, false when the chat had no turn running, or {\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (let ((buffer (or (gm/bagatelle-goatbetween--chat-by-id chat-id)
                      (error "No live chat %s" chat-id))))
      (list :stopped (if (gm/bagatelle-goatbetween--stop-turn buffer) t json-false)))))

;;;###autoload
(defun gm/bagatelle-goatbetween-close (chat-id)
  "Stop the chat whose id is CHAT-ID and kill its buffer.
This is what `hc kill' on the chat's herdr tab does.  The
chat is not deleted: as when a person kills a chat buffer, ECA
keeps it on the server, where it can be resumed.  Return base64
JSON: {\"closed\"}, false when the chat was gone already, or
{\"error\"}."
  (gm/bagatelle-goatbetween--b64-result
    (gm/bagatelle-goatbetween--require-eca)
    (let ((buffer (gm/bagatelle-goatbetween--chat-by-id chat-id)))
      (when buffer
        (gm/bagatelle-goatbetween--close-chat buffer))
      (list :closed (if buffer t json-false)))))

(provide 'bagatelle--eca-herdr-beads-goatbetween)
;;; bagatelle--eca-herdr-beads-goatbetween.el ends here
