;;; bagatelle--eca-herdr-beads.el --- Glue for agent work: ECA pseudocode, beads ids, expand-region  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau

;; Author: Guillaume Marceau
;; URL: https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads
;; Version: 0.1.0
;; Package-Requires: ((emacs "31.1") (herdr "0.1.0"))
;; Keywords: convenience, tools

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

;; Small helpers for working with coding agents from Emacs.  Each
;; section owns one prefix:
;;
;; - eca-pseudocode (gm/bagatelle-eca-pseudocode-):
;;   `gm/bagatelle-eca-pseudocode-replace-region' asks an ECA chat to
;;   replace the region's lines with pseudocode.  Needs ECA.
;; - beads (gm/bagatelle-beads-): a `gm/bagatelle-beads-id'
;;   thing-at-point for issue ids of the bd (beads) tracker, commands
;;   that run `bd show' and `bd list' in compilation buffers, clickable
;;   ids in those buffers, and an expand-region stop on a whole id.
;;   Needs the `bd' command.
;; - er (gm/bagatelle-er-): expand-region tweaks for buffers that hide
;;   markup, such as ECA chats.
;; - notify (gm/bagatelle-notify-): a desktop notification when an ECA
;;   chat waits on you, in bagatelle--eca-herdr-beads-notify.el, which
;;   this file loads.
;; - herdr (gm/bagatelle-herdr-): list, pick and send text to the
;;   agents running in herdr (ECA chats included), through herdr.el, in
;;   bagatelle--eca-herdr-beads-herdr.el, which this file loads.
;; - eca-herdr (gm/bagatelle-eca-herdr-): ECA chats as herdr-core
;;   terminals, in bagatelle--eca-herdr-beads-eca-herdr.el, which this
;;   file loads.  Needs ECA.
;;
;; Loading this file sets everything up, keys included (see "Keys" at
;; the end); there is no mode to turn on.

;;; Code:

(require 'cl-lib)
(require 'eieio)
(require 'seq)
(require 'subr-x)
(require 'thingatpt)
(require 'bagatelle--eca-herdr-beads-notify)
(require 'bagatelle--eca-herdr-beads-herdr)
(require 'bagatelle--eca-herdr-beads-eca-herdr)

;;;; eca-pseudocode: an ECA chat replaces lines with pseudocode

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

;;;; beads: bead ids at point, bd show and bd list

(defgroup gm/bagatelle-beads nil
  "Bead ids of the bd (beads) issue tracker."
  :group 'tools
  :prefix "gm/bagatelle-beads-")

(defcustom gm/bagatelle-beads-program "bd"
  "The beads `bd' command."
  :type 'string)

(defvar compilation-arguments)
(defvar compilation-filter-start)
(defvar compilation-max-output-line-length)
(defvar compilation-scroll-output)
(defvar er/try-expand-list)

(defvar gm/bagatelle-beads--prefix-cache (make-hash-table :test #'equal)
  "Beads root directory -> issue prefix, or nil when bd reports none.")

(defun gm/bagatelle-beads-root ()
  "Directory holding the beads database for `default-directory', or nil."
  (and (not (file-remote-p default-directory))
       (locate-dominating-file default-directory ".beads/metadata.json")))

(defun gm/bagatelle-beads-prefix ()
  "Issue prefix of the beads database for `default-directory', or nil."
  (when-let* ((root (gm/bagatelle-beads-root)))
    (let ((prefix (gethash root gm/bagatelle-beads--prefix-cache 'unset)))
      (when (eq prefix 'unset)
        (setq prefix
              (ignore-errors
                (let ((default-directory root))
                  (with-temp-buffer
                    (and (eql 0 (call-process gm/bagatelle-beads-program nil '(t nil) nil
                                              "config" "get" "issue_prefix"))
                         (string-trim (buffer-string)))))))
        (when (equal prefix "") (setq prefix nil))
        (puthash root prefix gm/bagatelle-beads--prefix-cache))
      prefix)))

(defun gm/bagatelle-beads-id-regexp ()
  "Regexp matching a bead id of this project, or nil.
An id counts only with the issue prefix of the beads database above
`default-directory' (such as proj-ee5.10), so ordinary hyphenated
words don't match."
  (when-let* ((prefix (gm/bagatelle-beads-prefix)))
    ;; Hash of 3-8 base36 chars (or a sequential number), then .N children.
    ;; \> so a hash starting with a digit (arch-5st) isn't cut to arch-5.
    (concat (regexp-quote prefix)
            "-\\(?:[0-9]+\\>\\|[a-z0-9]\\{3,8\\}\\)\\(?:\\.[0-9]+\\)*")))

(defun gm/bagatelle-beads--id-boundaries-p (start end)
  "Non-nil if START..END is not part of a longer word or a file path."
  (and (not (and (char-before start)
                 (string-match-p "[[:alnum:]_/-]" (string (char-before start)))))
       (not (and (char-after end)
                 (string-match-p "[[:alnum:]_/-]" (string (char-after end)))))))

(defun gm/bagatelle-beads--bounds-of-id-at-point ()
  "Bounds of the bead id at point, for `bounds-of-thing-at-point'."
  (when-let* ((regexp (gm/bagatelle-beads-id-regexp)))
    (let ((case-fold-search nil))
      (save-excursion
        (and (thing-at-point-looking-at regexp 40)
             (gm/bagatelle-beads--id-boundaries-p (match-beginning 0) (match-end 0))
             (cons (match-beginning 0) (match-end 0)))))))

(put 'gm/bagatelle-beads-id 'bounds-of-thing-at-point
     #'gm/bagatelle-beads--bounds-of-id-at-point)

(defun gm/bagatelle-beads-er-mark-id ()
  "Mark the whole bead id around point; do nothing when there is none.
In `er/try-expand-list', this makes expand-region stop on the id
\(proj-ee5.10) on its way from a part of it to the sentence."
  (when-let* ((bounds (bounds-of-thing-at-point 'gm/bagatelle-beads-id)))
    (goto-char (car bounds))
    (set-mark (cdr bounds))))

(defun gm/bagatelle-beads--er-stop-at-id (orig &rest args)
  "Select the whole bead id when an expansion from inside it would pass it.
`gm/bagatelle-beads-er-mark-id' alone is not enough: an id that ends a
sentence (\"proj-ee5.10.\") loses to a smaller expansion that takes in
the period.

This is around advice on `er--expand-region-1' (ORIG with ARGS).  It
changes the region after ORIG has pushed its history, so
`er/contract-region' still works."
  (let* ((start (if (use-region-p) (region-beginning) (point)))
         (end (if (use-region-p) (region-end) (point)))
         (bounds (bounds-of-thing-at-point 'gm/bagatelle-beads-id)))
    (prog1 (apply orig args)
      (when (and bounds
                 (<= (car bounds) start) (<= end (cdr bounds))
                 (not (and (= start (car bounds)) (= end (cdr bounds))))
                 (or (< (region-beginning) (car bounds))
                     (> (region-end) (cdr bounds))))
        (goto-char (car bounds))
        (set-mark (cdr bounds))))))

;; Add the stop to the default list as soon as er-basic-expansions has
;; built it: expand-region's mode-specific files copy the default list
;; when they load, and would miss a later addition.
(with-eval-after-load 'er-basic-expansions
  (setq-default er/try-expand-list
                (append (default-value 'er/try-expand-list)
                        '(gm/bagatelle-beads-er-mark-id)))
  (advice-add 'er--expand-region-1 :around #'gm/bagatelle-beads--er-stop-at-id))

(defun gm/bagatelle-beads--command-prefix ()
  "The start of the shell command `gm/bagatelle-beads-compile' runs."
  (concat "CLICOLOR_FORCE=1 " gm/bagatelle-beads-program " "))

(defun gm/bagatelle-beads-compile (args &optional name-function)
  "Show the output of bd with ARGS (a string), in color, in a compilation buffer.
A compilation buffer, so \\`g' runs the command again and the bead ids
in it become buttons.  Run bd from the beads root.  NAME-FUNCTION
names the buffer, as in `compilation-start'."
  (let ((default-directory (or (gm/bagatelle-beads-root) default-directory))
        ;; Keep the window at the top of bd's output.
        (compilation-scroll-output nil))
    ;; In the command, not `compilation-environment', so `recompile' keeps
    ;; it.  </dev/null: compile runs in a pty, where bd queries the terminal
    ;; and waits ~4s for a reply; without a tty stdin it skips the query.
    (compilation-start (concat (gm/bagatelle-beads--command-prefix) args " </dev/null")
                       nil name-function)))

(defun gm/bagatelle-beads--show-long-lines (_process)
  "Show long output lines whole in bd compilation buffers.
bd prints a paragraph as one long line, which compilation mode would
otherwise hide behind a \"[…]\" button
\(`compilation-max-output-line-length').

This runs in `compilation-start-hook' and sets the variable in the
buffer.  A `let' around `compilation-start' would not do: output
arrives after the `let' has ended, and `recompile' does not go through
`gm/bagatelle-beads-compile'."
  (when (string-prefix-p (gm/bagatelle-beads--command-prefix) (car compilation-arguments))
    (setq-local compilation-max-output-line-length nil)))
(add-hook 'compilation-start-hook #'gm/bagatelle-beads--show-long-lines)

(defun gm/bagatelle-beads--show (id)
  "Run `bd show ID' in color, in a compilation buffer named after ID."
  (gm/bagatelle-beads-compile (concat "show " (shell-quote-argument id))
                              (lambda (_mode) (format "*bd show %s*" id))))

;;;###autoload
(defun gm/bagatelle-beads-show-bead-at-point (id)
  "Show the bead ID with `bd show', in a buffer named after it.
Interactively, ID is the region's text, else the bead id at point,
else read from the minibuffer, so one key works wherever an id is
written."
  (interactive
   (list (or (and (use-region-p)
                  (string-trim (buffer-substring-no-properties
                                (region-beginning) (region-end))))
             (thing-at-point 'gm/bagatelle-beads-id t)
             (read-string "Bead: "))))
  (gm/bagatelle-beads--show id))

(defun gm/bagatelle-beads-list-candidates ()
  "The beads `bd list' shows, as (ID . SUBJECT) pairs, or nil.
Nil when there is no beads database, no prefix, or bd fails; SUBJECT
is the rest of the line (priority and title)."
  (when-let* ((regexp (gm/bagatelle-beads-id-regexp))
              (root (gm/bagatelle-beads-root)))
    (let ((default-directory root)
          pairs)
      (with-temp-buffer
        ;; `call-process' pipes, so like with </dev/null in
        ;; `gm/bagatelle-beads-compile', bd skips its terminal query.
        (call-process gm/bagatelle-beads-program nil '(t nil) nil "list" "--limit" "0")
        (goto-char (point-min))
        (while (< (point) (point-max))
          (let ((end (line-end-position)))
            (when (re-search-forward regexp end t)
              (push (cons (match-string-no-properties 0)
                          (string-trim (buffer-substring (match-end 0) end)))
                    pairs)))
          (forward-line 1))
        (nreverse pairs)))))

(defun gm/bagatelle-beads--read-id (prompt)
  "Read a bead id with PROMPT, completing on `bd list''s ids.
Candidates are annotated with their subject line.  When candidates
can't be built, fall back to plain `read-string'."
  (let ((candidates (gm/bagatelle-beads-list-candidates)))
    (if candidates
        (completing-read
         prompt
         (completion-table-with-metadata
          (mapcar #'car candidates)
          `((annotation-function
             . ,(lambda (candidate)
                  (cdr (assoc candidate candidates)))))))
      (read-string prompt))))

;;;###autoload
(defun gm/bagatelle-beads-show-bead (id)
  "Show the bead ID with `bd show', reading ID with completion.
Candidates are `bd list''s ids, each annotated with its priority and
title, so you can find a bead without knowing its id."
  (interactive (list (gm/bagatelle-beads--read-id "Bead: ")))
  (gm/bagatelle-beads--show id))

;;;###autoload
(defun gm/bagatelle-beads-show-beads (&optional parent)
  "List the project's beads with `bd list', in the *compilation* buffer.
Each id in the list is a button that shows its bead.  With PARENT (an
epic's id), list only its children, `bd list --parent'.
Interactively, a prefix argument prompts for PARENT, with completion."
  (interactive
   (list (when current-prefix-arg (gm/bagatelle-beads--read-id "Epic: "))))
  (gm/bagatelle-beads-compile (concat "list --limit 0"
                                      (when parent
                                        (concat " --parent " (shell-quote-argument parent))))))

;; The button `gm/bagatelle-beads--buttonize-ids' puts on each bead id
;; in compilation output (bd list, bd show, ...).
(define-button-type 'gm/bagatelle-beads-id-button
  'mouse-face 'highlight
  'follow-link t
  'help-echo "mouse-1, RET: bd show"
  'action (lambda (button) (gm/bagatelle-beads-show-bead-at-point (button-label button))))

(defun gm/bagatelle-beads--buttonize-ids ()
  "Make the bead ids in the latest compilation output into buttons.
Click or \\`RET' on one runs `bd show' on it, so you can walk from a
list to a bead, and from a bead to its parent or children."
  (when-let* ((regexp (gm/bagatelle-beads-id-regexp)))
    (let ((case-fold-search nil)
          (end (point)))                ; end of the new output
      (save-excursion
        (goto-char compilation-filter-start)
        (forward-line 0)                ; ids split across output chunks
        (while (re-search-forward regexp end t)
          (when (gm/bagatelle-beads--id-boundaries-p (match-beginning 0) (match-end 0))
            ;; No underline: the color and mouse-face mark the link.  An
            ;; explicit face, since buttons otherwise inherit `button'.
            ;; ansi-color colors with an overlay (wins over this face) or
            ;; a `font-lock-face', which this face would hide, so copy it.
            (make-text-button (match-beginning 0) (match-end 0)
                              :type 'gm/bagatelle-beads-id-button
                              'face (or (get-text-property (match-beginning 0)
                                                           'font-lock-face)
                                        '(:underline nil)))))))))

;; Depth 90, so it runs after `ansi-color-compilation-filter' removes
;; the escapes, which would otherwise sit against the ids and fail the
;; boundary check.
(add-hook 'compilation-filter-hook #'gm/bagatelle-beads--buttonize-ids 90)

;;;; er: expand-region where markup is hidden

(defun gm/bagatelle-er--skip-opening-backtick (&rest _)
  "Move point from the opening backtick of \=`name\=` onto the name.
Then expand-region starts with the word or symbol, as it does with
point on the first character, instead of jumping to the paragraph.
Do nothing when the region is active, or in Lisp modes, where
\=`foo\=' is quoting.

This is before advice on `er--expand-region-1'."
  (when (and (not (use-region-p))
             (not (derived-mode-p 'lisp-data-mode))
             (eq (char-after) ?`)
             (memq (char-syntax (or (char-after (1+ (point))) ?\s)) '(?w ?_)))
    (forward-char)))

(defun gm/bagatelle-er--keep-point (&rest _)
  "Keep point where expand-region put it, even next to invisible markup.
Where markup is hidden (an ECA chat, `markdown-hide-markup'), the
command loop would move point off the edge of an invisible backtick,
and the next expansion would start from \=`eca instead of eca and
skip the symbol.

This is after advice on `er/expand-region' and `er/contract-region'."
  (setq disable-point-adjustment t))

(with-eval-after-load 'expand-region-core
  (advice-add 'er--expand-region-1 :before #'gm/bagatelle-er--skip-opening-backtick)
  (advice-add 'er/expand-region :after #'gm/bagatelle-er--keep-point)
  (advice-add 'er/contract-region :after #'gm/bagatelle-er--keep-point))

;;;; Keys

;; The author's keys, bound when the file loads.  expand-region is a
;; separate package: the autoloads make its two keys load it on first
;; use even where it has no autoloads of its own.
(autoload 'er/expand-region "expand-region" nil t)
(autoload 'er/contract-region "expand-region" nil t)

(defun gm/bagatelle-beads--ensure-prefix (key)
  "Make KEY a prefix key in the global map, or signal an error.
A key that is unbound becomes a prefix key; one that already is a
prefix key is left alone.  A key bound to a command is an error that
names the command, and nothing is changed: unbind it first, or move
it, then load this package again."
  (let ((old (keymap-lookup (current-global-map) key)))
    ;; A number means a shorter prefix of KEY is unbound or is a command:
    ;; `keymap-global-set' then creates it, or fails by itself.
    (cond ((or (null old) (numberp old))
           (keymap-global-set key (make-sparse-keymap)))
          ((keymapp old))
          (t (error "%s is bound to `%s'; this package needs it as a prefix key for its own keys (unbind or move it, then load the package again)"
                    key old)))))

(gm/bagatelle-beads--ensure-prefix "C-c f")
(gm/bagatelle-beads--ensure-prefix "C-c e")
(keymap-global-set "C-c f b" #'gm/bagatelle-beads-show-bead-at-point)
(keymap-global-set "C-c f B" #'gm/bagatelle-beads-show-bead)
(keymap-global-set "C-c e h" #'gm/bagatelle-herdr-send)
(keymap-global-set "M-=" #'er/expand-region)
(keymap-global-set "M-+" #'er/contract-region)

(provide 'bagatelle--eca-herdr-beads)
;;; bagatelle--eca-herdr-beads.el ends here
