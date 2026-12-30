;;; bagatelle--eca-herdr-beads-herdr.el --- List, pick and send to the agents in herdr, ECA chats included  -*- lexical-binding: t -*-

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

;; The agents running in herdr (Claude Code, Codex, ECA chats ...),
;; through herdr.el (https://github.com/srnnkls/herdr.el), which talks
;; to herdr-core over its socket:
;;
;; - `gm/bagatelle-herdr-agents' lists them.
;; - `gm/bagatelle-herdr-read-agent' picks one with herdr.el's
;;   `herdr-read-agent', the agent used last first.
;; - `gm/bagatelle-herdr-send' sends the region, or text read in the
;;   minibuffer (RET there refuses blank text), to the one picked with
;;   `herdr-agent-prompt', which keeps a draft half typed in Claude's
;;   prompt.
;;
;; The main file loads this one and binds the send command to C-c e h.
;;
;; ECA chats: an ECA chat stands in herdr-core as its goatbetween
;; (goatbetween/ in this repo), a herdr tab that reports the app "eca".
;; This file registers the goatbetween as a herdr.el harness, named
;; after its program `eca-herdr-goatbetween' (herdr.el runs a harness's
;; name as its program), and maps the app "eca" to it in
;; `herdr-agent-app-kinds'.  herdr.el then lists, picks and sends to
;; ECA chats like any agent; starting the harness runs
;; `eca-herdr-goatbetween --new' (a new chat), and resuming it runs
;; `eca-herdr-goatbetween CHAT', offering the ECA chats of the
;; directory, those open in Emacs (`gm/bagatelle-goatbetween-chats-in')
;; and those closed but kept by ECA's servers
;; (`gm/bagatelle-goatbetween-saved-chats-in'), that have no live
;; goatbetween yet, matched by the herdr tab's eca.chat label
;; (`gm/bagatelle-herdr-resumable-chats').  When each of them has
;; one, resuming signals `user-error' rather than ask for a chat id.  The program must be
;; on herdr-core's PATH: `task install:goatbetween' puts it there.
;; herdr.el starts it without waiting for its first report (advice on
;; `herdr-agent-start-session'): the goatbetween reports nothing until
;; this Emacs gave it its chat.  The same advice starts it unattached:
;; the chat is already an Emacs buffer, so no terminal shows the herdr
;; tab.  Visiting an ECA chat (the dashboard's RET, o and mouse,
;; `herdr-toggle-agent', `herdr-switch-agent') shows that buffer too,
;; found by the id in the herdr tab's eca.chat label: this file puts
;; `gm/bagatelle-herdr--show-chat' on `herdr-attach-functions'.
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
(require 'bagatelle--eca-herdr-beads-goatbetween)

;;;; The goatbetween harness (ECA chats)

(defconst gm/bagatelle-herdr-goatbetween-harness "eca-herdr-goatbetween"
  "The harness kind of a goatbetween, which stands in for an ECA chat.
herdr.el starts a harness by running its kind as the program, so this
is the goatbetween's program name.")

(herdr-agent-register-harness
 gm/bagatelle-herdr-goatbetween-harness
 :label "ECA"
 :arguments '((start "--new") (resume :reference))
 :sessions #'gm/bagatelle-herdr-resumable-chats)

(add-to-list 'herdr-agent-app-kinds
             (cons "eca" gm/bagatelle-herdr-goatbetween-harness))

(defun gm/bagatelle-herdr--tabbed-chats ()
  "Return the ids of the ECA chats that have a live goatbetween.
Each is the eca.chat label of a herdr tab the core runs.  A core that
cannot be asked signals its error: an unfiltered list would offer
chats whose resume the goatbetween refuses."
  (delq nil (mapcar (lambda (entry) (alist-get 'eca.chat (alist-get 'tokens entry)))
                    (herdr-terminal-entries))))

(defvar gm/bagatelle-herdr--chats-asked nil
  "The ECA chats of each directory, as an alist, while a picker reads.
Bound by `gm/bagatelle-herdr--refuse-when-every-chat-has-a-tab', so
that ECA's servers are asked once per directory, not once per look.")

(defun gm/bagatelle-herdr--chats-of (directory)
  "Return the ECA chats of DIRECTORY, open or kept by ECA's servers.
The open ones are those of `gm/bagatelle-goatbetween-chats-in', the kept
ones those of `gm/bagatelle-goatbetween-saved-chats-in', which lists the
open ones too: each chat comes once, newest first."
  (cdr (or (assoc directory gm/bagatelle-herdr--chats-asked)
           (let* ((open (gm/bagatelle-goatbetween-chats-in directory))
                  (closed (seq-remove (lambda (chat) (assoc (car chat) open))
                                      (gm/bagatelle-goatbetween-saved-chats-in directory)))
                  (asked (cons directory
                               (sort (append open closed)
                                     (lambda (a b) (time-less-p (nth 2 b) (nth 2 a)))))))
             (push asked gm/bagatelle-herdr--chats-asked)
             asked))))

(defun gm/bagatelle-herdr-resumable-chats (directory)
  "Return the ECA chats of DIRECTORY that resuming may offer.
They are those of `gm/bagatelle-herdr--chats-of', open in Emacs or
closed but kept by ECA's server, that have no live goatbetween:
the goatbetween refuses a chat that has one, and reopens a closed one."
  (let ((tabbed (gm/bagatelle-herdr--tabbed-chats)))
    (seq-remove (lambda (chat) (member (car chat) tabbed))
                (gm/bagatelle-herdr--chats-of directory))))

(defun gm/bagatelle-herdr--refuse-when-every-chat-has-a-tab
    (read kind directories)
  "Call READ with KIND and DIRECTORIES, unless no ECA chat is left to resume.
Around advice for `herdr-agent-read-session-among', through which
herdr.el's resume pickers read.  For the goatbetween harness, when
DIRECTORIES have chats, open or kept by ECA's servers, but each has a
live herdr tab, signal `user-error': herdr.el would otherwise ask for a
session reference, as if the directories had no chat.  ECA's servers
are asked once for the whole read."
  (if (not (equal kind gm/bagatelle-herdr-goatbetween-harness))
      (funcall read kind directories)
    (let ((gm/bagatelle-herdr--chats-asked nil))
      (when (and (seq-some #'gm/bagatelle-herdr--chats-of directories)
                 (not (seq-some #'gm/bagatelle-herdr-resumable-chats directories)))
        (user-error "No ECA chat to resume: each chat of %s already has a herdr tab"
                    (mapconcat #'abbreviate-file-name directories ", ")))
      (funcall read kind directories))))

(advice-add 'herdr-agent-read-session-among :around
            #'gm/bagatelle-herdr--refuse-when-every-chat-has-a-tab)

(defvar gm/bagatelle-herdr-chat-start-seconds 30
  "Seconds a goatbetween started from herdr.el has to get its chat.
Until then Emacs looks at its herdr tab, to show the chat once it has one.")

(defun gm/bagatelle-herdr--start-goatbetween-without-waiting
    (start kind name &rest args)
  "Call START with KIND, NAME and ARGS; never wait for nor attach a goatbetween.
Around advice for `herdr-agent-start-session', through which herdr.el
starts and resumes every agent.  By default herdr.el then holds Emacs
until the new herdr tab reports its status, but a goatbetween reports
nothing until it has its chat, which it asks this Emacs for: the two
would wait on each other.  So the goatbetween harness starts with
:wait nil, as herdr.el's dashboards start agents, and herdr.el takes up
its status once it comes.  It also starts with :attach nil: the ECA
chat is already an Emacs buffer, so no terminal shows the herdr tab.
Instead, once the goatbetween has its chat, Emacs shows the chat's
buffer, or, should it end first, the reason it printed: see
`gm/bagatelle-herdr--show-when-started'."
  (if (not (equal kind gm/bagatelle-herdr-goatbetween-harness))
      (apply start kind name args)
    (let ((session (apply start kind name
                          (thread-first (copy-sequence args)
                                        (plist-put :wait nil)
                                        (plist-put :attach nil)))))
      (when (herdr-agent-session-p session)
        (gm/bagatelle-herdr--show-when-started
         (herdr-agent-session-server session) (herdr-agent-session-terminal session)
         (+ (float-time) gm/bagatelle-herdr-chat-start-seconds)))
      session)))

(advice-add 'herdr-agent-start-session :around
            #'gm/bagatelle-herdr--start-goatbetween-without-waiting)

(defun gm/bagatelle-herdr--show-when-started (server-key terminal deadline)
  "Show the chat of goatbetween TERMINAL on SERVER-KEY once it has one.
Or, should the goatbetween end first, show the line it printed last,
which says why.  Each look is a timer that asks herdr-core for the
herdr tab without waiting for its answer, so Emacs is never held: the
goatbetween asks this same Emacs for its chat.  The chat is the one
the herdr tab's eca.chat label names.  After DEADLINE, a `float-time',
say the herdr tab has no chat and stop looking."
  (run-with-timer
   0.2 nil
   (lambda ()
     (let ((again (lambda (&rest _)
                    (gm/bagatelle-herdr--started-tab server-key terminal deadline nil))))
       (herdr-agent--with-server server-key
         (herdr-request-async
          "terminal.get" `((terminal . ,terminal))
          (lambda (tab)
            (gm/bagatelle-herdr--started-tab server-key terminal deadline tab))
          again))))))

(defun gm/bagatelle-herdr--started-tab (server-key terminal deadline tab)
  "Act on TAB, the `terminal.get' answer for goatbetween TERMINAL on SERVER-KEY.
TAB nil means herdr-core gave no answer.  See
`gm/bagatelle-herdr--show-when-started' for DEADLINE."
  (let ((chat-id (alist-get 'eca.chat (alist-get 'labels tab))))
    (cond
     (chat-id
      ;; Not from the process filter answering herdr.el: a timer, as
      ;; any command would.
      (run-with-timer
       0 nil
       (lambda ()
         (condition-case err
             (gm/bagatelle-herdr--show-chat
              `((agent . ,gm/bagatelle-herdr-goatbetween-harness)
                (terminal_id . ,terminal)
                (tokens . ((eca.chat . ,chat-id)))))
           (user-error (message "%s" (error-message-string err)))))))
     ((equal (alist-get 'state tab) "finished")
      (let ((said (lambda (text)
                    (message "%s"
                             (or (car (last (split-string (or text "") "\n" t "[ \t\r]+")))
                                 (format "herdr tab %s ended before it had an ECA chat"
                                         terminal))))))
        (herdr-agent--with-server server-key
          (herdr-request-async
           "terminal.read" `((terminal . ,terminal))
           (lambda (answer) (funcall said (alist-get 'text answer)))
           (lambda (_err) (funcall said nil))))))
     ((< (float-time) deadline)
      (gm/bagatelle-herdr--show-when-started server-key terminal deadline))
     (t
      (message "herdr tab %s has no ECA chat after %ss"
               terminal gm/bagatelle-herdr-chat-start-seconds)))))

(defun gm/bagatelle-herdr--show-chat (entry)
  "Show the ECA chat of goatbetween ENTRY and return its buffer.
Return nil for an entry of any other harness.  On `herdr-attach-functions',
ahead of `herdr-agent-attach-entry', so that herdr.el's dashboard (RET,
o, a click), `herdr-toggle-agent' and `herdr-switch-agent' show an ECA
chat's own buffer rather than attach its herdr tab in a terminal.  The
chat is the one whose id that tab's eca.chat label names.  A display
action herdr.el binds, `herdr-display-buffer-action', places the
buffer; without one it goes through `pop-to-buffer'.  Signal
`user-error' when the herdr tab has no eca.chat label yet, or no chat
of that id is open."
  (when (equal (alist-get 'agent entry) gm/bagatelle-herdr-goatbetween-harness)
    (let* ((chat-id (alist-get 'eca.chat (alist-get 'tokens entry)))
           (buffer (and chat-id (featurep 'eca-chat)
                         (gm/bagatelle-goatbetween--chat-by-id chat-id))))
      (cond
       ((not chat-id)
        (user-error "No eca.chat label yet on herdr tab %s"
                    (alist-get 'terminal_id entry)))
       ((not buffer)
        (user-error "ECA chat %s has no open buffer" chat-id)))
      (if herdr-display-buffer-action
          (display-buffer buffer herdr-display-buffer-action)
        (pop-to-buffer buffer))
      buffer)))

(add-hook 'herdr-attach-functions #'gm/bagatelle-herdr--show-chat)

;;;; Listing, picking and sending

(defun gm/bagatelle-herdr-agents ()
  "Return the entries of the agents running in herdr, ECA chats included.
They are the entries of `herdr-agent-sessions'."
  (herdr-agent-sessions))

(defun gm/bagatelle-herdr-read-agent (&optional prompt)
  "Ask for an agent in herdr with PROMPT and return its entry.
PROMPT defaults to \"Agent: \".  The picker is `herdr-read-agent',
which puts the agent used last first.  Signal `user-error' when no
agent runs."
  (let ((agents (gm/bagatelle-herdr-agents)))
    (unless agents (user-error "No agent is running in herdr"))
    (herdr-read-agent (or prompt "Agent: ") agents)))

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
(defun gm/bagatelle-herdr-send (text &optional entry)
  "Send TEXT to the agent ENTRY in herdr and submit it.
Interactively, TEXT is the active region, or else read in the
minibuffer, where RET refuses blank text, and ENTRY is read with
`gm/bagatelle-herdr-read-agent'.  From Lisp, ENTRY nil reads it too.
ENTRY may be any agent, an ECA chat's goatbetween included.  TEXT
goes through `herdr-agent-prompt': a draft standing in Claude's prompt
is set aside with Claude's stash key and comes back after TEXT, rather
than making herdr-core hold TEXT and drop it.  The agent becomes the
one used last."
  (interactive
   (list (if (use-region-p)
             (buffer-substring-no-properties (region-beginning) (region-end))
           (gm/bagatelle-herdr--read-text "Send to agent: "))))
  (when (string-blank-p text) (user-error "Nothing to send"))
  (let* ((entry (or entry (gm/bagatelle-herdr-read-agent)))
         (target (cons (alist-get 'server_key entry) (alist-get 'terminal_id entry))))
    (herdr-agent-prompt target text)
    (message "Sent to %s" (or (alist-get 'name entry) (cdr target)))))

(define-obsolete-function-alias 'gm/bagatelle-herdr-send-claude
  #'gm/bagatelle-herdr-send "2026-12-19")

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
