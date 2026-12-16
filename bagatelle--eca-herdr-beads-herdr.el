;;; bagatelle--eca-herdr-beads-herdr.el --- List and pick Claude terminals in herdr  -*- lexical-binding: t -*-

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

;; Not used yet.  This file keeps the herdr code that
;; replace-with-pseudocode used before it moved to ECA chats: list the
;; live Claude Code terminals in herdr with `hc ls --json', and read
;; one with completion.  New herdr features will build on it.
;;
;; `bagatelle--eca-herdr-beads' does not load this file.  To use it:
;;   (require 'bagatelle--eca-herdr-beads-herdr)
;; Needs herdr's `hc' command.

;;; Code:

(require 'seq)
(require 'subr-x)

(defgroup gm/bagatelle-herdr nil
  "Talk to Claude Code sessions running in herdr."
  :group 'tools
  :prefix "gm/bagatelle-herdr-")

(defcustom gm/bagatelle-herdr-program "hc"
  "The herdr `hc' command."
  :type 'string)

(defvar gm/bagatelle-herdr-claude-terminal nil
  "The herdr terminal last chosen with `gm/bagatelle-herdr-read-claude-terminal'.
An address such as \"t6\", or nil.")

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

(defun gm/bagatelle-herdr-read-claude-terminal ()
  "Ask for a Claude terminal in herdr and return its address.
The default is `gm/bagatelle-herdr-claude-terminal'.  Each candidate
is an address and its herdr tab, such as \"t6 project / Planner\", so
typing a tab name finds its terminal.  Save the address in
`gm/bagatelle-herdr-claude-terminal'.  Signal `user-error' on empty
input when there is no default."
  (let* ((candidates (mapcar (lambda (terminal) (format "%s %s" (car terminal) (cdr terminal)))
                             (gm/bagatelle-herdr-claude-terminals)))
         (default (and gm/bagatelle-herdr-claude-terminal
                       (or (seq-find (lambda (candidate)
                                       (string-prefix-p
                                        (concat gm/bagatelle-herdr-claude-terminal " ")
                                        candidate))
                                     candidates)
                           gm/bagatelle-herdr-claude-terminal)))
         (choice (completing-read (format-prompt "Claude terminal" default)
                                  candidates nil nil nil nil default)))
    (when (string-blank-p choice) (user-error "No terminal"))
    (setq gm/bagatelle-herdr-claude-terminal (car (split-string choice)))))

(provide 'bagatelle--eca-herdr-beads-herdr)
;;; bagatelle--eca-herdr-beads-herdr.el ends here
