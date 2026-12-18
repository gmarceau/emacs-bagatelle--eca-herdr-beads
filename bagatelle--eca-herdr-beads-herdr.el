;;; bagatelle--eca-herdr-beads-herdr.el --- List, pick and send to Claude agents in herdr  -*- lexical-binding: t -*-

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

;; The Claude Code agents running in herdr, through herdr.el
;; (https://github.com/srnnkls/herdr.el), which talks to herdr-core
;; over its socket:
;;
;; - `gm/bagatelle-herdr-claude-terminals' lists them.
;; - `gm/bagatelle-herdr-read-claude-terminal' picks one with
;;   herdr.el's `herdr-read-agent', the agent used last first.
;; - `gm/bagatelle-herdr-send-claude' types the region, or text read in
;;   the minibuffer, into the one picked and submits it.
;;
;; The main file loads this one and binds the send command to C-c e h.
;;
;; herdr.el only remembers an agent as the last one used when its own
;; commands reach it; `herdr-agent-run' does not.  The send command
;; therefore calls herdr.el's private `herdr--record-session-target'
;; until herdr.el has a public way.
;;
;; herdr.el's pickers all read through `herdr-read-entry', which must
;; match and gives no default.  ido-completing-read+ then offers an
;; empty "" choice first, and RET picks nothing.  Once
;; ido-completing-read+ loads, this file advises `herdr-read-entry' to
;; give the first choice as the default while ido-completing-read+ is
;; the `completing-read-function', so that choice leads and RET picks
;; it.  (ido-completing-read+'s own list of callers to leave alone,
;; `ido-cr+-nil-def-alternate-behavior-list', does not work here: it
;; looks for the caller on the call stack, which native-compiled
;; herdr.el leaves out.)

;;; Code:

(require 'seq)
(require 'subr-x)
(require 'herdr)
(require 'herdr-agent)

(defun gm/bagatelle-herdr-claude-terminals ()
  "Return the entries of the Claude Code agents running in herdr.
They are the entries of `herdr-agent-sessions' whose `agent' is
exactly \"claude\"."
  (seq-filter (lambda (entry) (equal (alist-get 'agent entry) "claude"))
              (herdr-agent-sessions)))

(defun gm/bagatelle-herdr-read-claude-terminal (&optional prompt)
  "Ask for a Claude agent in herdr with PROMPT and return its entry.
PROMPT defaults to \"Claude agent: \".  The picker is
`herdr-read-agent', which puts the agent used last first.  Signal
`user-error' when no Claude agent runs."
  (let ((claude (gm/bagatelle-herdr-claude-terminals)))
    (unless claude (user-error "No Claude agent is running in herdr"))
    (herdr-read-agent (or prompt "Claude agent: ") claude)))

;;;###autoload
(defun gm/bagatelle-herdr-send-claude (text &optional entry)
  "Type TEXT into the Claude agent ENTRY in herdr and submit it.
Interactively, TEXT is the active region, or else read in the
minibuffer, and ENTRY is read with
`gm/bagatelle-herdr-read-claude-terminal'.  From Lisp, ENTRY nil
reads it too.  The agent becomes the one used last."
  (interactive
   (list (if (use-region-p)
             (buffer-substring-no-properties (region-beginning) (region-end))
           (read-string "Send to Claude: "))))
  (when (string-blank-p text) (user-error "Nothing to send"))
  (let* ((entry (or entry (gm/bagatelle-herdr-read-claude-terminal)))
         (target (cons (alist-get 'server_key entry) (alist-get 'terminal_id entry))))
    (herdr-agent-run target text)
    (herdr--record-session-target target)
    (message "Sent to %s" (or (alist-get 'name entry) (cdr target)))))

(defun gm/bagatelle-herdr--ido-first-default (read-entry &rest args)
  "Call READ-ENTRY with ARGS, the first choice as default under ido-cr+.
Around advice for `herdr-read-entry'.  While `completing-read-function'
is `ido-completing-read+', a read that must match and has no default
gets the first choice as its default, so ido-completing-read+ does not
put an empty \"\" choice first."
  (if (not (eq completing-read-function 'ido-completing-read+))
      (apply read-entry args)
    (let* ((ido completing-read-function)
           (completing-read-function
            (lambda (prompt collection &optional predicate require-match
                            initial-input hist def &rest rest)
              (apply ido prompt collection predicate require-match initial-input hist
                     (or def (and require-match
                                  (car (all-completions "" collection predicate))))
                     rest))))
      (apply read-entry args))))

(with-eval-after-load 'ido-completing-read+
  (advice-add 'herdr-read-entry :around #'gm/bagatelle-herdr--ido-first-default))

(provide 'bagatelle--eca-herdr-beads-herdr)
;;; bagatelle--eca-herdr-beads-herdr.el ends here
