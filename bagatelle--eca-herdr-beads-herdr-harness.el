;;; bagatelle--eca-herdr-beads-herdr-harness.el --- The goatbetween as a herdr.el harness: ECA chats in herdr.el's agent list  -*- lexical-binding: t -*-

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

;; An ECA chat stands in herdr-core as its goatbetween (goatbetween/
;; in this repo), a herdr tab that reports the app "eca".  This file
;; registers the goatbetween as a herdr.el harness, so that herdr.el's
;; agent list starts, resumes and shows ECA chats.  Prefix
;; gm/bagatelle-herdr-harness-.
;;
;; The harness is named after its program `eca-herdr-goatbetween'
;; (herdr.el runs a harness's name as its program), and the app "eca"
;; maps to it in `herdr-agent-app-kinds'.  herdr.el then lists, picks
;; and sends to ECA chats like any agent; starting the harness runs
;; `eca-herdr-goatbetween --new' (a new chat), and resuming it runs
;; `eca-herdr-goatbetween CHAT', offering the ECA chats of the
;; directory, those open in Emacs (`gm/bagatelle-goatbetween-chats-in')
;; and those closed but kept by ECA's servers
;; (`gm/bagatelle-goatbetween-saved-chats-in'), that have no live
;; goatbetween yet, matched by the herdr tab's eca.chat label
;; (`gm/bagatelle-herdr-harness-resumable-chats').  When each of them
;; has one, resuming signals `user-error' rather than ask for a chat
;; id.  The program must be on herdr-core's PATH: `task
;; install:goatbetween' puts it there.
;;
;; herdr.el starts it without waiting for its first report (advice on
;; `herdr-agent-start-session'): the goatbetween reports nothing until
;; this Emacs gave it its chat.  The same advice starts it unattached:
;; the chat is already an Emacs buffer, so no terminal shows the herdr
;; tab.  Visiting an ECA chat (the dashboard's RET, o and mouse,
;; `herdr-toggle-agent', `herdr-switch-agent') shows that buffer too,
;; found by the id in the herdr tab's eca.chat label: this file puts
;; `gm/bagatelle-herdr-harness--show-chat' on `herdr-attach-functions'.
;;
;; herdr.el's dashboard would start the harness of the row at point, or
;; claude away from a row, without asking.  Advice here makes its n, N
;; and r keys ask for the harness every time: n and N offer the
;; goatbetween, r the row's harness, else the goatbetween.  In the
;; Terminals section, n and N still open a terminal without asking.

;;; Code:

(require 'seq)
(require 'subr-x)
(require 'herdr)
(require 'herdr-agent)
(require 'bagatelle--eca-herdr-beads-goatbetween)

(defconst gm/bagatelle-herdr-harness-name "eca-herdr-goatbetween"
  "The harness kind of a goatbetween, which stands in for an ECA chat.
herdr.el starts a harness by running its kind as the program, so this
is the goatbetween's program name.")

(herdr-agent-register-harness
 gm/bagatelle-herdr-harness-name
 :label "ECA"
 :arguments '((start "--new") (resume :reference))
 :sessions #'gm/bagatelle-herdr-harness-resumable-chats)

(add-to-list 'herdr-agent-app-kinds
             (cons "eca" gm/bagatelle-herdr-harness-name))

(defun gm/bagatelle-herdr-harness--tabbed-chats ()
  "Return the ids of the ECA chats that have a live goatbetween.
Each is the eca.chat label of a herdr tab the core runs.  A core that
cannot be asked signals its error: an unfiltered list would offer
chats whose resume the goatbetween refuses."
  (delq nil (mapcar (lambda (entry) (alist-get 'eca.chat (alist-get 'tokens entry)))
                    (herdr-terminal-entries))))

(defvar gm/bagatelle-herdr-harness--chats-asked nil
  "The ECA chats of each directory, as an alist, while a picker reads.
Bound by `gm/bagatelle-herdr-harness--refuse-when-every-chat-has-a-tab', so
that ECA's servers are asked once per directory, not once per look.")

(defun gm/bagatelle-herdr-harness--chats-of (directory)
  "Return the ECA chats of DIRECTORY, open or kept by ECA's servers.
The open ones are those of `gm/bagatelle-goatbetween-chats-in', the kept
ones those of `gm/bagatelle-goatbetween-saved-chats-in', which lists the
open ones too: each chat comes once, newest first."
  (cdr (or (assoc directory gm/bagatelle-herdr-harness--chats-asked)
           (let* ((open (gm/bagatelle-goatbetween-chats-in directory))
                  (closed (seq-remove (lambda (chat) (assoc (car chat) open))
                                      (gm/bagatelle-goatbetween-saved-chats-in directory)))
                  (asked (cons directory
                               (sort (append open closed)
                                     (lambda (a b) (time-less-p (nth 2 b) (nth 2 a)))))))
             (push asked gm/bagatelle-herdr-harness--chats-asked)
             asked))))

(defun gm/bagatelle-herdr-harness-resumable-chats (directory)
  "Return the ECA chats of DIRECTORY that resuming may offer.
They are those of `gm/bagatelle-herdr-harness--chats-of', open in Emacs or
closed but kept by ECA's server, that have no live goatbetween:
the goatbetween refuses a chat that has one, and reopens a closed one."
  (let ((tabbed (gm/bagatelle-herdr-harness--tabbed-chats)))
    (seq-remove (lambda (chat) (member (car chat) tabbed))
                (gm/bagatelle-herdr-harness--chats-of directory))))

(defun gm/bagatelle-herdr-harness--refuse-when-every-chat-has-a-tab
    (read kind directories)
  "Call READ with KIND and DIRECTORIES, unless no ECA chat is left to resume.
Around advice for `herdr-agent-read-session-among', through which
herdr.el's resume pickers read.  For the goatbetween harness, when
DIRECTORIES have chats, open or kept by ECA's servers, but each has a
live herdr tab, signal `user-error': herdr.el would otherwise ask for a
session reference, as if the directories had no chat.  ECA's servers
are asked once for the whole read."
  (if (not (equal kind gm/bagatelle-herdr-harness-name))
      (funcall read kind directories)
    (let ((gm/bagatelle-herdr-harness--chats-asked nil))
      (when (and (seq-some #'gm/bagatelle-herdr-harness--chats-of directories)
                 (not (seq-some #'gm/bagatelle-herdr-harness-resumable-chats directories)))
        (user-error "No ECA chat to resume: each chat of %s already has a herdr tab"
                    (mapconcat #'abbreviate-file-name directories ", ")))
      (funcall read kind directories))))

(advice-add 'herdr-agent-read-session-among :around
            #'gm/bagatelle-herdr-harness--refuse-when-every-chat-has-a-tab)

(defvar gm/bagatelle-herdr-harness-chat-start-seconds 30
  "Seconds a goatbetween started from herdr.el has to get its chat.
Until then Emacs looks at its herdr tab, to show the chat once it has one.")

(defun gm/bagatelle-herdr-harness--start-goatbetween-without-waiting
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
`gm/bagatelle-herdr-harness--show-when-started'."
  (if (not (equal kind gm/bagatelle-herdr-harness-name))
      (apply start kind name args)
    (let ((session (apply start kind name
                          (thread-first (copy-sequence args)
                                        (plist-put :wait nil)
                                        (plist-put :attach nil)))))
      (when (herdr-agent-session-p session)
        (gm/bagatelle-herdr-harness--show-when-started
         (herdr-agent-session-server session) (herdr-agent-session-terminal session)
         (+ (float-time) gm/bagatelle-herdr-harness-chat-start-seconds)))
      session)))

(advice-add 'herdr-agent-start-session :around
            #'gm/bagatelle-herdr-harness--start-goatbetween-without-waiting)

(defun gm/bagatelle-herdr-harness--show-when-started (server-key terminal deadline)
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
                    (gm/bagatelle-herdr-harness--started-tab server-key terminal deadline nil))))
       (herdr-agent--with-server server-key
         (herdr-request-async
          "terminal.get" `((terminal . ,terminal))
          (lambda (tab)
            (gm/bagatelle-herdr-harness--started-tab server-key terminal deadline tab))
          again))))))

(defun gm/bagatelle-herdr-harness--started-tab (server-key terminal deadline tab)
  "Act on TAB, the `terminal.get' answer for goatbetween TERMINAL on SERVER-KEY.
TAB nil means herdr-core gave no answer.  See
`gm/bagatelle-herdr-harness--show-when-started' for DEADLINE."
  (let ((chat-id (alist-get 'eca.chat (alist-get 'labels tab))))
    (cond
     (chat-id
      ;; Not from the process filter answering herdr.el: a timer, as
      ;; any command would.
      (run-with-timer
       0 nil
       (lambda ()
         (condition-case err
             (gm/bagatelle-herdr-harness--show-chat
              `((agent . ,gm/bagatelle-herdr-harness-name)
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
      (gm/bagatelle-herdr-harness--show-when-started server-key terminal deadline))
     (t
      (message "herdr tab %s has no ECA chat after %ss"
               terminal gm/bagatelle-herdr-harness-chat-start-seconds)))))

(defun gm/bagatelle-herdr-harness--show-chat (entry)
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
  (when (equal (alist-get 'agent entry) gm/bagatelle-herdr-harness-name)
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

(add-hook 'herdr-attach-functions #'gm/bagatelle-herdr-harness--show-chat)

;;;; Which harness the dashboard starts

(declare-function herdr-status-entry-at-point "herdr-status")
(declare-function herdr-status--in-terminals-p "herdr-status")

(defvar gm/bagatelle-herdr-harness--chosen nil
  "The harness the user picked for the dashboard command running now, or nil.
Bound by the advice on `herdr-status-new' and `herdr-status-new-choosing',
and returned by `herdr-status--new-harness' while bound.")

(defun gm/bagatelle-herdr-harness--read-harness (default)
  "Read a registered harness, offering DEFAULT; RET alone takes DEFAULT."
  (completing-read (format-prompt "Harness" default)
                   (mapcar #'car herdr-agent-harnesses)
                   nil t nil nil default))

(defun gm/bagatelle-herdr-harness--harness-chosen (new-harness)
  "Return the harness picked for the running command, else call NEW-HARNESS.
Around advice for `herdr-status--new-harness', through which herdr.el's
dashboard decides the harness of `herdr-status-new-agent' and of the
new-agent menu."
  (or gm/bagatelle-herdr-harness--chosen (funcall new-harness)))

(defun gm/bagatelle-herdr-harness--ask-harness (command)
  "Call COMMAND, the dashboard's n or N, with the harness read first.
Around advice for `herdr-status-new' and `herdr-status-new-choosing'.
Outside the dashboard's Terminals section, read the harness, offering
the goatbetween whatever the row at point: RET alone starts an ECA
chat.  `herdr-status-new' then starts it at once, and
`herdr-status-new-choosing' opens the new-agent menu with it chosen.
In the Terminals section, COMMAND opens a terminal and nothing is read."
  (if (herdr-status--in-terminals-p)
      (funcall command)
    (let ((gm/bagatelle-herdr-harness--chosen
           (gm/bagatelle-herdr-harness--read-harness gm/bagatelle-herdr-harness-name)))
      (funcall command))))

(defun gm/bagatelle-herdr-harness--ask-resume-harness (resume kind)
  "Call RESUME, `herdr-status-resume', with KIND, read every time.
Around advice whose interactive form replaces the command's own, which
reads the harness only under a prefix argument.  The harness offered is
the one of the row at point, else the goatbetween."
  (interactive
   (list (gm/bagatelle-herdr-harness--read-harness
          (or (alist-get 'agent (herdr-status-entry-at-point))
              gm/bagatelle-herdr-harness-name))))
  (funcall resume kind))

(advice-add 'herdr-status--new-harness :around
            #'gm/bagatelle-herdr-harness--harness-chosen)
(advice-add 'herdr-status-new :around #'gm/bagatelle-herdr-harness--ask-harness)
(advice-add 'herdr-status-new-choosing :around
            #'gm/bagatelle-herdr-harness--ask-harness)
(advice-add 'herdr-status-resume :around
            #'gm/bagatelle-herdr-harness--ask-resume-harness)

(provide 'bagatelle--eca-herdr-beads-herdr-harness)
;;; bagatelle--eca-herdr-beads-herdr-harness.el ends here
