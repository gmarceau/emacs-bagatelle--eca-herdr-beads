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
;; - `gm/bagatelle-herdr-send-claude' sends the region, or text read in
;;   the minibuffer (RET there refuses blank text), to the one picked with `herdr-agent-prompt', which
;;   keeps a draft half typed in Claude's prompt.
;;
;; The main file loads this one and binds the send command to C-c e h.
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

(defun gm/bagatelle-herdr--exit-unless-blank ()
  "Exit the minibuffer, unless its text is blank.
On blank text, show \" [Nothing to send]\" and keep the minibuffer
open."
  (interactive)
  (if (string-blank-p (minibuffer-contents-no-properties))
      (minibuffer-message " [Nothing to send]")
    (exit-minibuffer)))

(defvar-keymap gm/bagatelle-herdr--text-map
  :doc "Minibuffer keymap for text to send: RET refuses blank text."
  :parent minibuffer-local-map
  "RET" #'gm/bagatelle-herdr--exit-unless-blank
  "C-j" #'gm/bagatelle-herdr--exit-unless-blank)

(defun gm/bagatelle-herdr--read-text (prompt)
  "Read text to send in the minibuffer with PROMPT.
RET on blank text keeps the minibuffer open and shows
\" [Nothing to send]\", so typing can go on."
  (read-from-minibuffer prompt nil gm/bagatelle-herdr--text-map))

;;;###autoload
(defun gm/bagatelle-herdr-send-claude (text &optional entry)
  "Send TEXT to the Claude agent ENTRY in herdr and submit it.
Interactively, TEXT is the active region, or else read in the
minibuffer, where RET refuses blank text, and ENTRY is read with
`gm/bagatelle-herdr-read-claude-terminal'.  From Lisp, ENTRY nil
reads it too.  TEXT goes through `herdr-agent-prompt': a draft
standing in Claude's prompt is set aside with Claude's stash key and
comes back after TEXT, rather than making herdr-core hold TEXT and
drop it.  The agent becomes the one used last."
  (interactive
   (list (if (use-region-p)
             (buffer-substring-no-properties (region-beginning) (region-end))
           (gm/bagatelle-herdr--read-text "Send to Claude: "))))
  (when (string-blank-p text) (user-error "Nothing to send"))
  (let* ((entry (or entry (gm/bagatelle-herdr-read-claude-terminal)))
         (target (cons (alist-get 'server_key entry) (alist-get 'terminal_id entry))))
    (herdr-agent-prompt target text)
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
