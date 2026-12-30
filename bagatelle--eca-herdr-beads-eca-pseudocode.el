;;; bagatelle--eca-herdr-beads-eca-pseudocode.el --- Replace the region's lines with pseudocode through an ECA chat  -*- lexical-binding: t -*-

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

;; `gm/bagatelle-eca-pseudocode-replace-region' sends the region's
;; lines to an ECA chat, which writes them back as pseudocode; the
;; lines are replaced when the chat's turn ends.  Prefix
;; gm/bagatelle-eca-pseudocode-.  Needs ECA, which is not required at
;; load time.

;;; Code:

(require 'cl-lib)
(require 'eieio)
(require 'subr-x)

(defgroup gm/bagatelle-eca-pseudocode nil
  "Ask an ECA chat to replace lines of code with pseudocode."
  :group 'tools
  :prefix "gm/bagatelle-eca-pseudocode-")

(defcustom gm/bagatelle-eca-pseudocode-timeout 1200
  "Seconds to wait for the chat's turn to end before giving up.
After that the buffer is writable again and the lines stay."
  :type 'integer)

(defcustom gm/bagatelle-eca-pseudocode-instructions
  "Rewrite it as pseudocode: the same steps in the same order, with \
the same nesting and indentation, in short plain words instead of \
syntax."
  "What the chat is asked to do with the code.
It goes in the middle of the request, between the sentence that names
the input file and the one that names the output file."
  :type 'string)

(defvar gm/bagatelle-eca-pseudocode-chat nil
  "The ECA chat buffer last chosen, or nil.
It is the default of `gm/bagatelle-eca-pseudocode-read-chat'.")

;; ECA is not required at load time.  These are ECA's; the ones whose
;; names have a double hyphen are internal to ECA: there is no public
;; way to send to one given chat, to read its draft, to create a chat
;; for a given session, or to list the sessions, chat titles and
;; workspace folders.
(defvar eca--sessions)
(defvar eca-chat-finished-hook)
(defvar eca-chat--title)
(defvar eca-chat--custom-title)
(declare-function eca-session "eca-util" ())
(declare-function eca-session-for-root "eca-util" (root))
(declare-function eca--session-workspace-folders "eca-util" (session))
(declare-function eca-chat-buffers "eca-chat" (session))
(declare-function eca-chat-status "eca-chat" (buffer))
(declare-function eca-chat--prompt-content "eca-chat" ())
(declare-function eca-chat--send-prompt "eca-chat" (session prompt))
(declare-function eca-chat--new-chat "eca-chat" (session))
(declare-function eca-chat--get-last-buffer "eca-chat" (session))

(defun gm/bagatelle-eca-pseudocode--chat-title (buffer)
  "Return the title of the ECA chat in BUFFER, or its buffer name."
  (with-current-buffer buffer
    (or (bound-and-true-p eca-chat--custom-title)
        (bound-and-true-p eca-chat--title)
        (buffer-name))))

(defun gm/bagatelle-eca-pseudocode-chats ()
  "Return the open ECA chats, as (LABEL . BUFFER) pairs.
LABEL is the workspace folder's name and the chat's title, such as
\"dotfiles: Fix the tests\".  Labels are unique: a repeated one gets
the buffer name added."
  (let (seen chats)
    (dolist (session (and (boundp 'eca--sessions) (mapcar #'cdr eca--sessions)))
      (let ((workspace (file-name-nondirectory
                        (directory-file-name
                         (or (car (eca--session-workspace-folders session)) "")))))
        (dolist (buffer (eca-chat-buffers session))
          (let ((label (format "%s: %s" workspace
                               (gm/bagatelle-eca-pseudocode--chat-title buffer))))
            (when (member label seen)
              (setq label (format "%s (%s)" label (buffer-name buffer))))
            (push label seen)
            (push (cons label buffer) chats)))))
    (nreverse chats)))

(defun gm/bagatelle-eca-pseudocode-read-chat ()
  "Ask for an open ECA chat and return its buffer.
The candidates are the labels of `gm/bagatelle-eca-pseudocode-chats',
so typing a workspace or a title finds the chat.  The default is
`gm/bagatelle-eca-pseudocode-chat' when it is still open.  Remember
the choice there.  Signal `user-error' when no chat is open, or on
empty input when there is no default."
  (let* ((chats (or (gm/bagatelle-eca-pseudocode-chats)
                    (user-error "No ECA chat is open; start one with M-x eca")))
         (default (car (rassq gm/bagatelle-eca-pseudocode-chat chats)))
         (choice (completing-read (format-prompt "ECA chat" default)
                                  (mapcar #'car chats) nil t nil nil default)))
    (setq gm/bagatelle-eca-pseudocode-chat
          (or (cdr (assoc choice chats)) (user-error "No chat")))))

(defun gm/bagatelle-eca-pseudocode-new-chat ()
  "Start a new chat in the ECA session that owns `default-directory'.
Return the new chat's buffer, and remember it in
`gm/bagatelle-eca-pseudocode-chat'.  Do not start a session: signal
`user-error' when none owns the folder."
  (let ((session (eca-session-for-root default-directory)))
    (unless session
      (user-error "No ECA session owns %s; start one there with M-x eca"
                  (abbreviate-file-name default-directory)))
    (eca-chat--new-chat session)
    (setq gm/bagatelle-eca-pseudocode-chat (eca-chat--get-last-buffer session))))

(cl-defstruct (gm/bagatelle-eca-pseudocode--request
               (:constructor gm/bagatelle-eca-pseudocode--request-create)
               (:copier nil))
  "One run of `gm/bagatelle-eca-pseudocode-replace-region'."
  buffer          ; the buffer whose lines are replaced
  start stop      ; markers around the lines
  first-line last-line
  newline         ; "\n" when the lines end with a newline, else ""
  chat chat-name  ; the ECA chat buffer, and its name for messages
  input output    ; the temporary files
  on-finished on-killed ; the hook functions set in the chat buffer
  timer
  done)           ; non-nil once finished

(defun gm/bagatelle-eca-pseudocode--make-request (beg end chat)
  "Return a `gm/bagatelle-eca-pseudocode--request' for lines BEG to END, for CHAT.
Expand BEG and END to full lines and count lines from the buffer's
start, even when narrowed.  Leave the files, hooks and timer unset."
  (let ((beg (save-excursion (goto-char beg) (line-beginning-position)))
        (end (save-excursion (goto-char end) (if (bolp) end (line-beginning-position 2)))))
    (gm/bagatelle-eca-pseudocode--request-create
     :buffer (current-buffer)
     :start (copy-marker beg)
     :stop (copy-marker end t)
     :first-line (line-number-at-pos beg t)
     :last-line (line-number-at-pos (max beg (1- end)) t)
     :newline (if (eq (char-before end) ?\n) "\n" "")
     :chat chat
     :chat-name (and (buffer-live-p chat) (buffer-name chat)))))

(defun gm/bagatelle-eca-pseudocode--prompt (request)
  "Return the text sent to the chat for REQUEST.
It names the input file, the buffer's file name and line range when
the buffer visits a file, the instructions, and the output file."
  (with-slots (buffer first-line last-line input output)
      request
    (format "Read the code in %s%s. %s Write only the pseudocode to %s \
\(it exists and is empty: overwrite it), and change no other file."
            input
            (if (buffer-file-name buffer)
                (format ", lines %d-%d of %s" first-line last-line
                        (abbreviate-file-name (buffer-file-name buffer)))
              "")
            gm/bagatelle-eca-pseudocode-instructions
            output)))

(defun gm/bagatelle-eca-pseudocode--release (request)
  "Mark REQUEST done and undo its setup.
Cancel the timer, remove the hooks from the chat buffer, make
REQUEST's buffer writable again, delete the input file and free the
markers.  Leave the output file."
  (with-slots (buffer start stop chat input on-finished on-killed timer done)
      request
    (setf done t)
    (when timer (cancel-timer timer))
    (when (buffer-live-p chat)
      (with-current-buffer chat
        (remove-hook 'eca-chat-finished-hook on-finished t)
        (remove-hook 'kill-buffer-hook on-killed t)))
    (when (buffer-live-p buffer)
      (with-current-buffer buffer (setq buffer-read-only nil)))
    (delete-file input)
    (set-marker start nil)
    (set-marker stop nil)))

(defun gm/bagatelle-eca-pseudocode--finish (request &optional failure)
  "Finish REQUEST: the chat's turn ended, or FAILURE happened.
FAILURE is nil or a string that says what went wrong.  Do nothing when
REQUEST is already finished.  Undo the setup with
`gm/bagatelle-eca-pseudocode--release'.  Without FAILURE, when the
output file has text, replace the lines with it, as one undo step.
Delete the output file, unless its text could not be used: then keep
it and name it in the message."
  (with-slots (buffer start stop first-line last-line newline chat-name output done)
      request
    (unless done
      (unwind-protect
          (let ((text (if (file-exists-p output)
                          (with-temp-buffer
                            (insert-file-contents output)
                            (string-trim-right (buffer-string)))
                        "")))
            (cond (failure)
                  ((string-empty-p text) (setq failure "the chat wrote nothing"))
                  ((not (buffer-live-p buffer)) (setq failure "the buffer was killed")))
            (cond ((not failure)
                   (with-current-buffer buffer
                     (let ((buffer-read-only nil))
                       (undo-boundary)
                       (save-excursion
                         (goto-char start)
                         (delete-region start stop)
                         (insert text newline))))
                   (delete-file output)
                   (message "Pseudocode from %s replaced lines %d-%d"
                            chat-name first-line last-line))
                  ((string-empty-p text)
                   (delete-file output)
                   (message "No pseudocode from %s for lines %d-%d (%s)"
                            chat-name first-line last-line failure))
                  (t
                   (message "Pseudocode from %s for lines %d-%d not used (%s); it is in %s"
                            chat-name first-line last-line failure output))))
        (gm/bagatelle-eca-pseudocode--release request)))))

;;;###autoload
(defun gm/bagatelle-eca-pseudocode-replace-region (beg end chat)
  "Replace the lines from BEG to END with pseudocode written by an ECA chat.
CHAT is the chat buffer.  Interactively, read the chat with
`gm/bagatelle-eca-pseudocode-read-chat'; with a prefix argument, start
a new chat with `gm/bagatelle-eca-pseudocode-new-chat' instead.

Expand the region to full lines.  Write the lines to a temporary file
in the root of CHAT's ECA workspace, and send CHAT a request that
names that file, the buffer's file name and line range,
`gm/bagatelle-eca-pseudocode-instructions', and an output file next
to it.  Make the buffer read-only until CHAT's turn ends, then replace
the lines with the output file's text.  This runs asynchronously.
Undo or revert to get the code back.  Give up after
`gm/bagatelle-eca-pseudocode-timeout' seconds, or when CHAT is
killed.  Delete both files when done.  Return the request.

Signal an error when the buffer is read-only, so a second run on the
same buffer is refused while the first one runs.  Signal `user-error'
when CHAT is not open, is busy, or has a draft in its prompt (sending
would wipe it).  Interactively, also signal `user-error' when there is
no active region."
  (interactive (progn
                 (barf-if-buffer-read-only)
                 (unless (use-region-p) (user-error "No region"))
                 (require 'eca nil t)
                 (list (region-beginning) (region-end)
                       (if current-prefix-arg
                           (gm/bagatelle-eca-pseudocode-new-chat)
                         (gm/bagatelle-eca-pseudocode-read-chat)))))
  (require 'eca nil t)
  (barf-if-buffer-read-only)
  (unless (buffer-live-p chat) (user-error "The ECA chat is not open"))
  (unless (eq (eca-chat-status chat) 'idle)
    (user-error "%s is busy; try again when its turn ends" (buffer-name chat)))
  (unless (string-empty-p (or (with-current-buffer chat (eca-chat--prompt-content)) ""))
    (user-error "%s has a draft in its prompt; send or clear it first" (buffer-name chat)))
  (let* ((session (or (with-current-buffer chat (eca-session))
                      (user-error "%s has no ECA session" (buffer-name chat))))
         (root (file-name-as-directory (car (eca--session-workspace-folders session))))
         (request (gm/bagatelle-eca-pseudocode--make-request beg end chat))
         (extension (and buffer-file-name (file-name-extension buffer-file-name)))
         (sent nil))
    (with-slots (start stop first-line last-line chat-name input output on-finished on-killed timer)
        request
      (setf input (make-temp-file (expand-file-name ".pseudocode-in-" root) nil
                                  (if extension (concat "." extension) ".txt")
                                  (buffer-substring-no-properties start stop))
            output (make-temp-file (expand-file-name ".pseudocode-out-" root) nil ".txt")
            on-finished (lambda () (gm/bagatelle-eca-pseudocode--finish request))
            on-killed (lambda () (gm/bagatelle-eca-pseudocode--finish
                                  request "the chat was closed")))
      (unwind-protect
          (progn
            (with-current-buffer chat
              (add-hook 'eca-chat-finished-hook on-finished nil t)
              (add-hook 'kill-buffer-hook on-killed nil t)
              (let ((inhibit-read-only t))
                (eca-chat--send-prompt session (gm/bagatelle-eca-pseudocode--prompt request))))
            (setq sent t))
        (unless sent
          (gm/bagatelle-eca-pseudocode--release request)
          (delete-file output)))
      (setf timer (run-with-timer gm/bagatelle-eca-pseudocode-timeout nil
                                  #'gm/bagatelle-eca-pseudocode--finish
                                  request "timed out"))
      (setq buffer-read-only t)
      (deactivate-mark)
      (message "Sent lines %d-%d to %s" first-line last-line chat-name)
      request)))

(provide 'bagatelle--eca-herdr-beads-eca-pseudocode)
;;; bagatelle--eca-herdr-beads-eca-pseudocode.el ends here
