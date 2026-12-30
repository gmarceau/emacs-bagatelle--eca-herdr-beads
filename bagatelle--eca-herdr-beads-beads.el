;;; bagatelle--eca-herdr-beads-beads.el --- Bead ids at point, bd show and bd list in compilation buffers  -*- lexical-binding: t -*-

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

;; For the issue ids of the bd (beads) tracker: a
;; `gm/bagatelle-beads-id' thing-at-point, commands that run `bd show'
;; and `bd list' in compilation buffers, clickable ids in those
;; buffers, and an expand-region stop on a whole id.  Prefix
;; gm/bagatelle-beads-.  Needs the `bd' command.

;;; Code:

(require 'subr-x)
(require 'thingatpt)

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

(provide 'bagatelle--eca-herdr-beads-beads)
;;; bagatelle--eca-herdr-beads-beads.el ends here
