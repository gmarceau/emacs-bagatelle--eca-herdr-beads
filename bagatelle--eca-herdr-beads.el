;;; bagatelle--eca-herdr-beads.el --- Glue for agent work: herdr Claude sessions, beads ids, expand-region  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau

;; Author: Guillaume Marceau
;; URL: https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads
;; Version: 0.1.0
;; Package-Requires: ((emacs "31.1"))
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
;; - herdr (gm/bagatelle-herdr-): list the live Claude Code terminals
;;   in herdr, and `gm/bagatelle-herdr-replace-with-pseudocode', which
;;   asks one of them, through `hc send --wait', to replace the
;;   region's lines with pseudocode.  Needs herdr's `hc' command.
;; - beads (gm/bagatelle-beads-): a `gm/bagatelle-beads-id'
;;   thing-at-point for issue ids of the bd (beads) tracker, commands
;;   that run `bd show' and `bd list' in compilation buffers, clickable
;;   ids in those buffers, and an expand-region stop on a whole id.
;;   Needs the `bd' command.
;; - er (gm/bagatelle-er-): expand-region tweaks for buffers that hide
;;   markup, such as ECA chats.
;;
;; Loading this file sets everything up, keys included (see "Keys" at
;; the end); there is no mode to turn on.

;;; Code:

(require 'cl-lib)
(require 'eieio)
(require 'seq)
(require 'subr-x)
(require 'thingatpt)

;;;; herdr: Claude terminals and replace-with-pseudocode

(defgroup gm/bagatelle-herdr nil
  "Talk to Claude Code sessions running in herdr."
  :group 'tools
  :prefix "gm/bagatelle-herdr-")

(defcustom gm/bagatelle-herdr-program "hc"
  "The herdr `hc' command."
  :type 'string)

(defcustom gm/bagatelle-herdr-pseudocode-timeout 1200
  "Seconds `hc send --wait' waits for the Claude session's turn to end."
  :type 'integer)

(defcustom gm/bagatelle-herdr-pseudocode-command "/pseudocode"
  "The Claude slash command that turns code into pseudocode.
It is not part of Claude Code: write your own command or skill by
this name, or set this to one you have."
  :type 'string)

(defvar gm/bagatelle-herdr-pseudocode-terminal nil
  "The herdr terminal of the Claude session that writes pseudocode.
Nil until `gm/bagatelle-herdr-read-pseudocode-terminal' saves a choice.")

(defun gm/bagatelle-herdr-claude-terminals ()
  "Return the live Claude terminals in herdr, as (ADDRESS . WHERE) pairs.
ADDRESS is such as \"t6\", WHERE such as \"project / Tab\"."
  (with-temp-buffer
    (unless (eq 0 (call-process gm/bagatelle-herdr-program nil '(t nil) nil "ls" "--json"))
      (user-error "`hc ls' failed"))
    (goto-char (point-min))
    (let ((terminals (alist-get 'terminals (json-parse-buffer :object-type 'alist
                                                              :array-type 'list
                                                              :null-object nil))))
      (seq-keep (lambda (terminal)
                  (let-alist terminal
                    (when (and (equal .state "live") (string-match-p "claude" (or .agent "")))
                      (cons .address .where))))
                terminals))))

(defun gm/bagatelle-herdr-read-pseudocode-terminal ()
  "Ask for a Claude terminal in herdr and return its address.
The default is `gm/bagatelle-herdr-pseudocode-terminal'.  Each
candidate is an address and its herdr tab, such as \"t6 project /
Planner\", so typing a tab name finds its terminal.  Save the address
in `gm/bagatelle-herdr-pseudocode-terminal'.  Signal `user-error' on
empty input when there is no default."
  (let* ((candidates (mapcar (lambda (terminal) (format "%s %s" (car terminal) (cdr terminal)))
                             (gm/bagatelle-herdr-claude-terminals)))
         (default (and gm/bagatelle-herdr-pseudocode-terminal
                       (or (seq-find (lambda (candidate)
                                       (string-prefix-p
                                        (concat gm/bagatelle-herdr-pseudocode-terminal " ")
                                        candidate))
                                     candidates)
                           gm/bagatelle-herdr-pseudocode-terminal)))
         (choice (completing-read (format-prompt "Claude terminal" default)
                                  candidates nil nil nil nil default)))
    (when (string-blank-p choice) (user-error "No terminal"))
    (setq gm/bagatelle-herdr-pseudocode-terminal (car (split-string choice)))))

(cl-defstruct (gm/bagatelle-herdr--request
               (:constructor gm/bagatelle-herdr--request-create)
               (:copier nil))
  "One run of `gm/bagatelle-herdr-replace-with-pseudocode'."
  buffer          ; the buffer whose lines are replaced
  start stop      ; markers around the lines
  first-line last-line
  newline         ; "\n" when the lines end with a newline, else ""
  terminal        ; the herdr terminal, such as "t6"
  input output)   ; the temporary files

(defun gm/bagatelle-herdr--make-request (beg end terminal)
  "Return a `gm/bagatelle-herdr--request' for lines BEG to END, for TERMINAL.
Expand BEG and END to full lines and count lines from the buffer's
start, even when narrowed.  Leave the temporary files unset."
  (let ((beg (save-excursion (goto-char beg) (line-beginning-position)))
        (end (save-excursion (goto-char end) (if (bolp) end (line-beginning-position 2)))))
    (gm/bagatelle-herdr--request-create
     :buffer (current-buffer)
     :start (copy-marker beg)
     :stop (copy-marker end t)
     :first-line (line-number-at-pos beg t)
     :last-line (line-number-at-pos (max beg (1- end)) t)
     :newline (if (eq (char-before end) ?\n) "\n" "")
     :terminal terminal)))

(defun gm/bagatelle-herdr--pseudocode-prompt (request)
  "Return the text that `hc send' types for REQUEST.
It names the input file, the buffer's file name and line range when
the buffer visits a file, and the output file."
  (with-slots (buffer first-line last-line input output)
      request
    (format "%s the code in %s%s. Write only the pseudocode to %s."
            gm/bagatelle-herdr-pseudocode-command
            input
            (if (buffer-file-name buffer)
                (format ", lines %d-%d of %s" first-line last-line
                        (abbreviate-file-name (buffer-file-name buffer)))
              "")
            output)))

(defun gm/bagatelle-herdr--pseudocode-finish (request process)
  "Finish REQUEST after `hc send --wait' PROCESS exits.
Make REQUEST's buffer writable again.  When PROCESS succeeded and the
output file has text, replace the lines with it, as one undo step, and
delete the output file; otherwise keep it and name it in the message,
with `hc''s output.  Delete the input file, PROCESS's buffer and the
markers."
  (with-slots (buffer start stop first-line last-line newline terminal input output)
      request
    (when (buffer-live-p buffer)
      (with-current-buffer buffer (setq buffer-read-only nil)))
    (let ((text (with-temp-buffer
                  (insert-file-contents output)
                  (string-trim-right (buffer-string)))))
      (if (or (/= 0 (process-exit-status process))
              (string-empty-p text)
              (not (buffer-live-p buffer)))
          (message "No pseudocode from %s for lines %d-%d; it goes to %s. hc: %s"
                   terminal first-line last-line output
                   (with-current-buffer (process-buffer process)
                     (string-trim (buffer-string))))
        (with-current-buffer buffer
          (undo-boundary)
          (save-excursion
            (goto-char start)
            (delete-region start stop)
            (insert text newline)))
        (delete-file output)
        (message "Pseudocode from %s replaced lines %d-%d" terminal first-line last-line)))
    (kill-buffer (process-buffer process))
    (delete-file input)
    (set-marker start nil)
    (set-marker stop nil)))

;;;###autoload
(defun gm/bagatelle-herdr-replace-with-pseudocode (beg end terminal)
  "Replace the lines from BEG to END with Claude's pseudocode for them.
Expand the region to full lines.  Write the lines to a temporary file
and send the Claude session in TERMINAL a request with `hc send
--wait': the file, the buffer's file name and line range, and an
output file.  Make the buffer read-only until the turn ends, then
replace the lines with the output file's text.  This runs
asynchronously.  Undo or revert to get the code back.  Return the `hc'
process.

Signal an error when the buffer is read-only, so a second run on the
same buffer waits for the first.  Interactively, also signal
`user-error' when there is no active region."
  (interactive (progn
                 (barf-if-buffer-read-only)
                 (unless (use-region-p) (user-error "No region"))
                 (list (region-beginning) (region-end)
                       (gm/bagatelle-herdr-read-pseudocode-terminal))))
  (barf-if-buffer-read-only)
  (let ((request (gm/bagatelle-herdr--make-request beg end terminal))
        (extension (and buffer-file-name (file-name-extension buffer-file-name))))
    (with-slots (start stop first-line last-line input output)
        request
      (setf input (make-temp-file "pseudocode-in-" nil
                                  (if extension (concat "." extension) ".txt")
                                  (buffer-substring-no-properties start stop))
            output (make-temp-file "pseudocode-out-" nil ".txt"))
      (prog1 (make-process
              :name "pseudocode"
              :buffer (generate-new-buffer " *pseudocode*")
              :command (list gm/bagatelle-herdr-program "send" "--wait"
                             "--timeout" (number-to-string gm/bagatelle-herdr-pseudocode-timeout)
                             terminal (gm/bagatelle-herdr--pseudocode-prompt request))
              :sentinel (lambda (process _event)
                          (unless (process-live-p process)
                            (gm/bagatelle-herdr--pseudocode-finish request process))))
        (setq buffer-read-only t)
        (deactivate-mark)
        (message "Sent lines %d-%d to %s" first-line last-line terminal)))))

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

(keymap-global-set "C-c f b" #'gm/bagatelle-beads-show-bead-at-point)
(keymap-global-set "C-c f B" #'gm/bagatelle-beads-show-bead)
(keymap-global-set "M-=" #'er/expand-region)
(keymap-global-set "M-+" #'er/contract-region)

(provide 'bagatelle--eca-herdr-beads)
;;; bagatelle--eca-herdr-beads.el ends here
