;;; bagatelle--eca-herdr-beads-herdr-contract-test.el --- Contract tests against herdr.el  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; These tests pin what this package assumes about herdr.el, and run
;; this package's functions on the real herdr.el: the fields
;; of an agent entry, the exact `agent' value of a Claude terminal, and
;; which terminals are not agents.  They call the real `herdr-agents'
;; and `herdr-read-entry'.  Only `herdr-api-terminal-list', herdr.el's
;; wrapper of the core's `terminal.list', is replaced: it answers with
;; a fixture recorded from a real core by `task fixtures:record'.
;;
;; The fixtures (test/fixtures/, or $BAGATELLE_FIXTURES_DIR) hold:
;;   t1 author   claude, live         t2 coder    codex, live
;;   t3 pi-one   pi, live             t4 shell    zsh, live
;;   t5 done     claude, exited       box/t1 far  claude on machine "box"
;;   t6 chat     a fake goatbetween: a program named goat that reports
;;               its status as app "eca" and is labelled eca.chat=c1,
;;               as an ECA chat's herdr tab does
;; terminal-list.json is the default answer (live terminals only),
;; terminal-list-all.json the answer to `:all t'.
;;
;; Run with `task test', which first loads test/test-deps.el.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'seq)
(require 'herdr)
(require 'bagatelle--eca-herdr-beads-herdr-send)
(require 'bagatelle--eca-herdr-beads-herdr-harness)

(defconst gm/bagatelle-herdr-contract-fixtures
  (expand-file-name
   (or (getenv "BAGATELLE_FIXTURES_DIR")
       (expand-file-name "fixtures"
                         (file-name-directory (or load-file-name buffer-file-name)))))
  "Directory of the recorded `terminal.list' answers.")

(defun gm/bagatelle-herdr-contract-fixture (name)
  "Return the fixture NAME (without .json), parsed as herdr.el parses answers."
  (with-temp-buffer
    (insert-file-contents (expand-file-name (concat name ".json")
                                            gm/bagatelle-herdr-contract-fixtures))
    (json-parse-buffer :object-type 'alist :array-type 'list
                       :null-object nil :false-object nil)))

(defvar gm/bagatelle-herdr-contract-calls nil
  "The arguments of each `herdr-api-terminal-list' call, newest first.")

(defmacro gm/bagatelle-herdr-with-fixture (name &rest body)
  "Run BODY with `herdr-api-terminal-list' answering the fixture NAME.
NAME is a file name in the fixtures directory, without .json.  The
arguments of each call go to `gm/bagatelle-herdr-contract-calls'."
  (declare (indent 1) (debug t))
  `(let ((answer (gm/bagatelle-herdr-contract-fixture ,name))
         (gm/bagatelle-herdr-contract-calls nil))
     (cl-letf (((symbol-function 'herdr-api-terminal-list)
                (lambda (&rest args)
                  (push args gm/bagatelle-herdr-contract-calls)
                  (copy-tree answer))))
       ,@body)))

(defun gm/bagatelle-herdr-contract-ids (entries)
  "Return the `terminal_id' of each of ENTRIES."
  (mapcar (lambda (entry) (alist-get 'terminal_id entry)) entries))

(defun gm/bagatelle-herdr-contract-claude (entries)
  "Return the ENTRIES whose `agent' is exactly \"claude\"."
  (seq-filter (lambda (entry) (equal (alist-get 'agent entry) "claude")) entries))

(ert-deftest gm/bagatelle-herdr-contract/agents-asks-for-live-terminals ()
  "The default (live) terminals are what `herdr-agents' asks for."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (herdr-agents)
    (should (equal gm/bagatelle-herdr-contract-calls '(nil)))))

(ert-deftest gm/bagatelle-herdr-contract/entry-fields ()
  "Each agent entry has the fields we read: terminal_id, agent, name."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let ((agents (herdr-agents)))
      (should agents)
      (dolist (entry agents)
        (dolist (field '(terminal_id agent name))
          (should (stringp (alist-get field entry))))))))

(ert-deftest gm/bagatelle-herdr-contract/claude-agent-value ()
  "A Claude terminal's agent is exactly \"claude\", here and on another machine."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let ((claude (gm/bagatelle-herdr-contract-claude (herdr-agents))))
      (should (equal (gm/bagatelle-herdr-contract-ids claude) '("t1" "box/t1")))
      (should (equal (mapcar (lambda (entry) (alist-get 'name entry)) claude)
                     '("author" "far"))))))

(ert-deftest gm/bagatelle-herdr-contract/other-harnesses-are-not-claude ()
  "Codex and pi terminals are agents under their own names."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let ((agents (herdr-agents)))
      (should (equal (alist-get 'agent (seq-find (lambda (e) (equal (alist-get 'name e) "coder"))
                                                 agents))
                     "codex"))
      (should (equal (alist-get 'agent (seq-find (lambda (e) (equal (alist-get 'name e) "pi-one"))
                                                 agents))
                     "pi")))))

(ert-deftest gm/bagatelle-herdr-contract/plain-shell-is-not-an-agent ()
  "A plain shell is left out of `herdr-agents'."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (should (equal (gm/bagatelle-herdr-contract-ids (herdr-agents))
                   '("t1" "t2" "t3" "t6" "box/t1")))))

(ert-deftest gm/bagatelle-herdr-contract/goatbetween-tab-is-the-goatbetween-harness ()
  "A herdr tab reporting app \"eca\" is an agent of the goatbetween harness.
Its program is not a harness: the reported app makes it an agent, and
`herdr-agent-app-kinds' maps \"eca\" to the goatbetween harness."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let ((chat (seq-find (lambda (e) (equal (alist-get 'name e) "chat")) (herdr-agents))))
      (should (equal (alist-get 'terminal_id chat) "t6"))
      (should (equal (alist-get 'agent chat) "eca-herdr-goatbetween"))
      (should (equal (alist-get 'agent_status chat) "idle")))
    (let ((herdr-agent-app-kinds (assoc-delete-all "eca" (copy-alist herdr-agent-app-kinds))))
      (should (equal (alist-get 'agent (seq-find (lambda (e) (equal (alist-get 'name e) "chat"))
                                                 (herdr-agents)))
                     "eca")))))

(defvar gm/bagatelle-herdr-contract--saved nil
  "Maps a directory to the chats ECA's servers keep, in the resume tests.")

(defmacro gm/bagatelle-herdr-contract-resuming (chats &rest body)
  "Run BODY where the directories' open ECA chats are CHATS, on the fixture core.
CHATS maps a directory to the chats `gm/bagatelle-goatbetween-chats-in'
answers for it.  The chats ECA's servers keep are those
`gm/bagatelle-herdr-contract--saved' maps a directory to, as
`gm/bagatelle-goatbetween-saved-chats-in' answers them.  The core is the
fixture `terminal-list', whose herdr tab t6 is labelled eca.chat=c1.
Within BODY, `asked' lists the directories asked for, `asked-servers' those
the servers were asked for, `offered' the choices the picker offered,
and `prompted' the prompts of `read-string'; the picker takes the
last choice."
  (declare (indent 1) (debug t))
  `(let (asked asked-servers offered prompted)
     (gm/bagatelle-herdr-contract-with-core "terminal-list"
       (cl-letf (((symbol-function 'gm/bagatelle-goatbetween-chats-in)
                  (lambda (directory)
                    (push directory asked)
                    (cdr (assoc directory ,chats))))
                 ((symbol-function 'gm/bagatelle-goatbetween-saved-chats-in)
                  (lambda (directory)
                    (push directory asked-servers)
                    (cdr (assoc directory gm/bagatelle-herdr-contract--saved))))
                 ((symbol-function 'completing-read)
                  (lambda (_prompt collection &rest _)
                    (setq offered (all-completions "" collection))
                    (car (last offered))))
                 ((symbol-function 'read-string)
                  (lambda (prompt &rest _) (push prompt prompted) "typed")))
         ,@body))))

(ert-deftest gm/bagatelle-herdr-contract/resume-offers-the-directorys-chats ()
  "The resume picker of herdr.el offers the goatbetween's ECA chats.
It asks `gm/bagatelle-goatbetween-chats-in' for the directory's chats and
answers the chosen one's id, which resume passes to the goatbetween."
  (gm/bagatelle-herdr-contract-resuming
      '(("/w" ("c3" "Newer chat" (0 200)) ("c2" "Fix the tests" (0 100))))
    (should (equal (herdr-agent-read-session "eca-herdr-goatbetween" "/w") "c2"))
    (should (member "/w" asked))
    (should (= (length offered) 2))
    (should (string-match-p "Newer chat" (car offered)))))

(ert-deftest gm/bagatelle-herdr-contract/resume-leaves-out-chats-with-a-tab ()
  "The resume picker leaves out a chat whose goatbetween is live.
The fixture's herdr tab t6 is labelled eca.chat=c1, as a real core reports
it: herdr.el gives it to us in the entry's tokens."
  (gm/bagatelle-herdr-contract-resuming
      '(("/w" ("c1" "Has a tab" (0 300)) ("c2" "Fix the tests" (0 100))))
    (should (equal (herdr-agent-read-session "eca-herdr-goatbetween" "/w") "c2"))
    (should (= (length offered) 1))
    (should-not (string-match-p "Has a tab" (car offered)))))

(ert-deftest gm/bagatelle-herdr-contract/resume-with-every-chat-tabbed-is-user-error ()
  "When every open chat has a herdr tab, resuming says so, and reads nothing.
herdr.el would otherwise ask for a session reference."
  (gm/bagatelle-herdr-contract-resuming '(("/w" ("c1" "Has a tab" (0 300))))
    (let ((err (should-error (herdr-agent-read-session "eca-herdr-goatbetween" "/w")
                             :type 'user-error)))
      (should (string-match-p "already has a herdr tab" (cadr err)))
      (should-not (string-match-p "open" (cadr err))))
    (should-not offered)
    (should-not prompted)))

(ert-deftest gm/bagatelle-herdr-contract/resume-offers-closed-chats-too ()
  "The picker offers the chats ECA's servers keep, merged with the open ones.
A chat both open and kept by its server is offered once; a kept chat
with a live herdr tab is left out; newest first; each server asked once."
  ;; obligation: surface-guarantee.ResumeInHerdr.OffersOnlyChatsWithoutAHerdrTab
  (let ((gm/bagatelle-herdr-contract--saved '(("/w" ("c2" "Fix the tests" (0 50)) ("c4" "Closed" (0 150))
                  ("c1" "Has a tab" (0 400))))))
    (gm/bagatelle-herdr-contract-resuming
        '(("/w" ("c3" "Open" (0 200)) ("c2" "Fix the tests" (0 100))))
      (should (equal (herdr-agent-read-session "eca-herdr-goatbetween" "/w") "c2"))
      (should (= (length offered) 3))
      (should (equal (mapcar (lambda (choice) (car (last (split-string choice))))
                             offered)
                     '("c3" "c4" "c2")))
      (should (equal asked-servers '("/w"))))))

(ert-deftest gm/bagatelle-herdr-contract/resume-of-closed-chats-after-every-open-one-tabbed ()
  "With every open chat tabbed, a closed chat is still on offer."
  (let ((gm/bagatelle-herdr-contract--saved '(("/w" ("c4" "Closed" (0 150))))))
    (gm/bagatelle-herdr-contract-resuming '(("/w" ("c1" "Has a tab" (0 300))))
      (should (equal (herdr-agent-read-session "eca-herdr-goatbetween" "/w") "c4")))))

(ert-deftest gm/bagatelle-herdr-contract/resume-with-a-failing-server-is-user-error ()
  "A server that fails or does not answer in time makes resuming fail.
It is not a shorter list, and nothing is offered."
  (gm/bagatelle-herdr-contract-resuming '(("/w" ("c2" "Fix the tests" (0 100))))
    (cl-letf (((symbol-function 'gm/bagatelle-goatbetween-saved-chats-in)
               (lambda (_) (user-error "The ECA server of /w failed chat/list"))))
      (should-error (herdr-agent-read-session "eca-herdr-goatbetween" "/w")
                    :type 'user-error))
    (should-not offered)
    (should-not prompted)))

(ert-deftest gm/bagatelle-herdr-contract/resume-looks-at-every-directory ()
  "One directory's chats all tabbed leaves the other directories' chats on offer.
The dashboard's resume reads among a directory and its worktrees."
  (gm/bagatelle-herdr-contract-resuming
      '(("/w" ("c1" "Has a tab" (0 300))) ("/wt" ("c2" "In the worktree" (0 100))))
    (should (equal (herdr-agent-read-session-among "eca-herdr-goatbetween" '("/w" "/wt"))
                   '("c2" . "/wt")))
    (should (= (length offered) 1))))

(ert-deftest gm/bagatelle-herdr-contract/resume-without-open-chats-asks-for-a-reference ()
  "With no open chat at all, herdr.el still asks for a chat's id, as before."
  (gm/bagatelle-herdr-contract-resuming '()
    (should (equal (herdr-agent-read-session "eca-herdr-goatbetween" "/w") "typed"))
    (should prompted)))

(ert-deftest gm/bagatelle-herdr-contract/resume-with-an-unreadable-core-fails ()
  "When the core cannot list its herdr tabs, resuming signals, offering nothing."
  (gm/bagatelle-herdr-contract-resuming '(("/w" ("c2" "Fix the tests" (0 100))))
    (cl-letf (((symbol-function 'herdr-api-terminal-list)
               (lambda (&rest _) (signal 'herdr-error '("no core")))))
      (let ((err (should-error (herdr-agent-read-session "eca-herdr-goatbetween" "/w"))))
        (should (string-match-p "no core" (error-message-string err)))))
    (should-not offered)
    (should-not prompted)))

(ert-deftest gm/bagatelle-herdr-contract/resume-of-other-harnesses-unchanged ()
  "Another harness's resume picker asks the core nothing."
  (gm/bagatelle-herdr-contract-resuming '()
    (cl-letf (((symbol-function 'herdr-api-terminal-list)
               (lambda (&rest _) (error "The core should not be asked")))
              ((symbol-function 'herdr-agent-claude-sessions)
               (lambda (_) '(("s1" "Claude session" (0 1))))))
      (let ((herdr-agent-harnesses
             (cons '("claude" :sessions herdr-agent-claude-sessions) herdr-agent-harnesses)))
        (should (equal (herdr-agent-read-session "claude" "/w") "s1"))))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-resume-with-every-chat-tabbed ()
  "The dashboard's resume (C-u r) says there is no chat to resume, and starts nothing."
  (require 'herdr-status)
  (gm/bagatelle-herdr-contract-starting
    (cl-letf (((symbol-function 'gm/bagatelle-goatbetween-chats-in)
               (lambda (_directory) '(("c1" "Has a tab" (0 100)))))
              ((symbol-function 'herdr-status--worktrees) #'ignore)
              ((symbol-function 'completing-read)
               (lambda (&rest _) (error "Nothing should be offered"))))
      (should-error (herdr-status-new-agent "eca-herdr-goatbetween" "/w" nil t)
                    :type 'user-error)
      (should-not awaited))))

(ert-deftest gm/bagatelle-herdr-contract/exited-agent-only-in-all ()
  "An exited Claude is not in the default answer, only in `:all t''s.
`herdr-agents' does not filter on state itself: it relies on the
default `terminal.list' leaving finished terminals out."
  (let ((all (gm/bagatelle-herdr-with-fixture "terminal-list-all"
               (herdr-agents))))
    (should (member "done" (mapcar (lambda (e) (alist-get 'name e))
                                   (gm/bagatelle-herdr-contract-claude all)))))
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (should-not (member "done" (mapcar (lambda (e) (alist-get 'name e)) (herdr-agents))))))

(ert-deftest gm/bagatelle-herdr-contract/read-entry-requires-claude ()
  "Only Claude terminals are offered with :require-agent \"claude\".
`herdr-read-entry' returns the chosen one's entry."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let (offered)
      (cl-letf (((symbol-function 'completing-read)
                 (lambda (_prompt collection &rest _)
                   (setq offered (all-completions "" collection))
                   (car (last offered)))))
        (let ((entry (herdr-read-entry "Claude: " (herdr-agents) :require-agent "claude")))
          (should (= (length offered) 2))
          (should (equal (alist-get 'terminal_id entry) "box/t1"))
          (should (equal (alist-get 'agent entry) "claude")))))))

(ert-deftest gm/bagatelle-herdr-contract/read-entry-without-claude-is-user-error ()
  "`herdr-read-entry' signals `user-error' when no Claude terminal is live."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let ((others (seq-remove (lambda (e) (equal (alist-get 'agent e) "claude"))
                              (herdr-agents))))
      (should-error (herdr-read-entry "Claude: " others :require-agent "claude")
                    :type 'user-error))))

;;;; This package's functions, on the real herdr.el

(defun gm/bagatelle-herdr-contract-terminal (name terminal)
  "Return TERMINAL's object in the fixture NAME, as `terminal.get' answers it."
  (seq-find (lambda (object) (equal (alist-get 'address object) terminal))
            (alist-get 'terminals (gm/bagatelle-herdr-contract-fixture name))))

(defmacro gm/bagatelle-herdr-contract-with-core (name &rest body)
  "Run BODY against the fixture NAME on a made-up server.
`herdr-socket-path' names a socket that does not exist, the agents'
kept names go to a temporary file, and the recent list starts empty.
`herdr-api-terminal-get' answers a terminal's object from the fixture
and `herdr-input-send', which types as a viewer, does nothing; BODY
may bind either again to record their calls."
  (declare (indent 1) (debug t))
  `(let* ((dir (make-temp-file "bagatelle-herdr-" t))
          (herdr-socket-path (expand-file-name "core.sock" dir))
          (herdr-agent-names-file (expand-file-name "names.eld" dir))
          (herdr--recent-session-targets nil))
     (unwind-protect
         (gm/bagatelle-herdr-with-fixture ,name
           (cl-letf (((symbol-function 'herdr-api-terminal-get)
                      (lambda (terminal &rest _)
                        (gm/bagatelle-herdr-contract-terminal ,name terminal)))
                     ((symbol-function 'herdr-input-send) #'ignore))
             ,@body))
       (delete-directory dir t))))

(defun gm/bagatelle-herdr-contract-named (name)
  "Return the entry of the agent NAME, as `gm/bagatelle-herdr-agents' gives it."
  (seq-find (lambda (entry) (equal (alist-get 'name entry) name))
            (gm/bagatelle-herdr-agents)))

(ert-deftest gm/bagatelle-herdr-contract/agents ()
  "`gm/bagatelle-herdr-agents' gives every agent, the ECA chat too, with a server key."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let ((agents (gm/bagatelle-herdr-agents)))
      (should (equal (gm/bagatelle-herdr-contract-ids agents) '("t1" "t2" "t3" "t6" "box/t1")))
      (dolist (entry agents)
        (should (equal (alist-get 'server_key entry) (herdr-server-key)))))))

(ert-deftest gm/bagatelle-herdr-contract/read-agent ()
  "Every agent is offered, and the chosen one's entry comes back."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let (offered)
      (cl-letf (((symbol-function 'completing-read)
                 (lambda (_prompt collection &rest _)
                   (setq offered (all-completions "" collection))
                   (seq-find (lambda (c) (string-match-p "chat" c)) offered))))
        (let ((entry (gm/bagatelle-herdr-read-agent)))
          (should (= (length offered) 5))
          (should (equal (alist-get 'agent entry) "eca-herdr-goatbetween")))))))

(ert-deftest gm/bagatelle-herdr-contract/read-agent-recent-first ()
  "The agent sent to last is offered first."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let (offered)
      (cl-letf (((symbol-function 'herdr-api-terminal-send) #'ignore)
                ((symbol-function 'completing-read)
                 (lambda (_prompt collection &rest _)
                   (setq offered (all-completions "" collection))
                   (car offered))))
        (gm/bagatelle-herdr-send "hi" (gm/bagatelle-herdr-contract-named "chat"))
        (should (equal (alist-get 'terminal_id (gm/bagatelle-herdr-read-agent))
                       "t6"))))))

(ert-deftest gm/bagatelle-herdr-contract/send-to-an-eca-chat ()
  "Text for an ECA chat goes straight through `terminal.send' to its herdr tab.
The goatbetween harness has no stash key, so nothing is typed first."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let (calls)
      (cl-letf (((symbol-function 'herdr-input-send)
                 (lambda (terminal text) (push (list 'typed terminal text) calls)))
                ((symbol-function 'herdr-api-terminal-send)
                 (lambda (&rest args) (push (cons herdr-socket-path args) calls))))
        (gm/bagatelle-herdr-send "do it" (gm/bagatelle-herdr-contract-named "chat")))
      (should (equal (nreverse calls) `((,(herdr-server-key) "t6" "do it")))))))

(ert-deftest gm/bagatelle-herdr-contract/send-claude ()
  "Claude's draft is stashed, then the text is sent to the agent's terminal.
The stash key and a prompt clear are typed in as a viewer would;
the text goes through `terminal.send' on the agent's server, which
submits it."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let ((entry (gm/bagatelle-herdr-contract-named "author"))
          calls)
      (cl-letf (((symbol-function 'herdr-input-send)
                 (lambda (terminal text) (push (list 'typed terminal text) calls)))
                ((symbol-function 'herdr-api-terminal-send)
                 (lambda (&rest args) (push (cons herdr-socket-path args) calls))))
        (gm/bagatelle-herdr-send "do it" entry))
      (should (equal (nreverse calls)
                     `((typed "t1" "\C-s\C-u")
                       (,(herdr-server-key) "t1" "do it")))))))

(ert-deftest gm/bagatelle-herdr-contract/send-claude-refuses-a-blocked-agent ()
  "A Claude waiting on a dialog is refused: nothing is typed or sent."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let ((entry (gm/bagatelle-herdr-contract-named "author"))
          calls)
      (cl-letf* ((get (symbol-function 'herdr-api-terminal-get))
                 ((symbol-function 'herdr-api-terminal-get)
                  (lambda (&rest args)
                    (cons '(status (state . "blocked")) (apply get args))))
                 ((symbol-function 'herdr-input-send)
                  (lambda (&rest args) (push args calls)))
                 ((symbol-function 'herdr-api-terminal-send)
                  (lambda (&rest args) (push args calls))))
        (should-error (gm/bagatelle-herdr-send "do it" entry) :type 'herdr-error))
      (should-not calls))))

;;;; herdr.el's pickers under ido-completing-read+

(require 'ido-completing-read+)

(defmacro gm/bagatelle-herdr-with-ido (offered &rest body)
  "Run BODY with `ido-completing-read+' as `completing-read-function'.
ido's own reader, `ido-completing-read', is replaced: it sets OFFERED
to the choices in the order shown and answers the first one, as RET
on empty input does."
  (declare (indent 1) (debug t))
  `(let ((completing-read-function #'ido-completing-read+))
     (cl-letf (((symbol-function 'ido-completing-read)
                (lambda (_prompt choices &rest _)
                  (setq ,offered choices)
                  (car choices))))
       ,@body)))

(ert-deftest gm/bagatelle-herdr-contract/ido-advises-read-entry ()
  "Loading ido-completing-read+ advises `herdr-read-entry'."
  (should (advice-member-p #'gm/bagatelle-herdr--ido-first-default 'herdr-read-entry)))

(ert-deftest gm/bagatelle-herdr-contract/ido-adds-empty-choice-without-advice ()
  "Without the advice, ido-cr+ puts \"\" first in a herdr.el picker.
This is the bug the advice fixes; it shows the other tests take the
path where it happens."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let (offered)
      (advice-remove 'herdr-read-entry #'gm/bagatelle-herdr--ido-first-default)
      (unwind-protect
          (gm/bagatelle-herdr-with-ido offered
            (should-not (herdr-read-entry "Claude: " (herdr-agents) :require-agent "claude"))
            (should (equal (car offered) "")))
        (advice-add 'herdr-read-entry :around #'gm/bagatelle-herdr--ido-first-default)))))

(ert-deftest gm/bagatelle-herdr-contract/ido-advice-without-call-stack ()
  "The advice works when ido-cr+ cannot see who called it.
Native-compiled herdr.el leaves `completing-read' and its caller off
the call stack, and ido-cr+ then ignores its caller lists.  Here
`ido-cr+--called-from-completing-read' answers nil to match."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let (offered)
      (cl-letf (((symbol-function 'ido-cr+--called-from-completing-read) #'ignore))
        (gm/bagatelle-herdr-with-ido offered
          (should (herdr-read-entry "Claude: " (herdr-agents) :require-agent "claude"))
          (should-not (member "" offered)))))))

(ert-deftest gm/bagatelle-herdr-contract/advice-leaves-other-readers-alone ()
  "With another `completing-read-function', the advice passes no default."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let (def)
      (cl-letf (((symbol-function 'completing-read)
                 (lambda (_prompt collection &optional _pred _req _init _hist d &rest _)
                   (setq def d)
                   (car (all-completions "" collection)))))
        (herdr-read-entry "Claude: " (herdr-agents) :require-agent "claude")
        (should-not def)))))

(ert-deftest gm/bagatelle-herdr-contract/ido-read-entry-no-empty-choice ()
  "Under ido-cr+, `herdr-read-entry' offers no \"\" and RET picks the first entry."
  (gm/bagatelle-herdr-with-fixture "terminal-list"
    (let (offered)
      (gm/bagatelle-herdr-with-ido offered
        (let ((entry (herdr-read-entry "Claude: " (herdr-agents) :require-agent "claude")))
          (should-not (member "" offered))
          (should (= (length offered) 2))
          (should (equal (alist-get 'agent entry) "claude")))))))

(ert-deftest gm/bagatelle-herdr-contract/ido-read-agent-no-empty-choice ()
  "Under ido-cr+, herdr.el's `herdr-read-agent' offers no \"\" either."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let (offered)
      (gm/bagatelle-herdr-with-ido offered
        (let ((entry (herdr-read-agent "Agent: " (herdr-agent-sessions))))
          (should-not (member "" offered))
          (should entry))))))

(ert-deftest gm/bagatelle-herdr-contract/ido-read-agent-recent-first ()
  "Under ido-cr+, the send command's picker leads with the agent sent to last."
  (gm/bagatelle-herdr-contract-with-core "terminal-list"
    (let (offered)
      (cl-letf (((symbol-function 'herdr-api-terminal-send) #'ignore))
        (gm/bagatelle-herdr-send "hi" (gm/bagatelle-herdr-contract-named "far"))
        (gm/bagatelle-herdr-with-ido offered
          (should (equal (alist-get 'terminal_id (gm/bagatelle-herdr-read-agent))
                         "box/t1"))
          (should-not (member "" offered)))))))

;;;; Starting and resuming an ECA chat, on the real herdr.el

(defmacro gm/bagatelle-herdr-contract-starting (&rest body)
  "Run BODY where the real herdr.el starts agents on a made-up core.
`herdr-api-terminal-run' answers a new terminal t9 running the program
it was asked to run, which has reported nothing yet, as a new
goatbetween has not; the core's server and its events are left
out, and `herdr-attach-terminal' attaches nothing.  herdr.el's agent
records start empty.  Within BODY, `attached'
lists the terminals herdr.el attached, `awaited' the agent
sessions whose status herdr.el takes up when the herdr tab reports it,
and `watched' the (SERVER-KEY TERMINAL) of each one whose chat this
package shows once it has one."
  (declare (indent 0) (debug t))
  `(let ((attached nil)
         (awaited nil)
         (watched nil)
         (herdr-agent--sessions (make-hash-table :test #'equal))
         (herdr-agent--buffers (make-hash-table :test #'eq))
         (herdr-agent--projects (make-hash-table :test #'equal)))
     (gm/bagatelle-herdr-contract-with-core "terminal-list"
       (cl-letf (((symbol-function 'herdr-start-server-if-needed) #'ignore)
                 ((symbol-function 'herdr-agent--subscribe-before-start) #'ignore)
                 ((symbol-function 'herdr-status-request-refresh) #'ignore)
                 ((symbol-function 'herdr-api-terminal-run)
                  (lambda (&rest args)
                    (let ((terminal (copy-tree (gm/bagatelle-herdr-contract-terminal
                                                "terminal-list" "t6"))))
                      (setf (alist-get 'address terminal) "t9"
                            (alist-get 'name terminal) (plist-get args :name)
                            (alist-get 'argv terminal) (plist-get args :argv)
                            (alist-get 'status terminal) nil
                            (alist-get 'reported terminal) nil)
                      terminal)))
                 ((symbol-function 'herdr-attach-terminal)
                  (lambda (terminal &rest _)
                    (push terminal attached)
                    (error "No terminal should be attached")))
                 ((symbol-function 'herdr-agent--refresh-when-ready)
                  (lambda (session _deadline) (push session awaited)))
                 ((symbol-function 'gm/bagatelle-herdr-harness--show-when-started)
                  (lambda (server-key terminal _deadline)
                    (push (list server-key terminal) watched))))
         ,@body))))

(defun gm/bagatelle-herdr-contract-check-chat-tab (session awaited watched)
  "Check SESSION, a goatbetween just started, AWAITED and WATCHED.
herdr.el knows it as an attached agent with no buffer, and takes up its
status once the herdr tab reports it.  This package shows its chat
once it has one."
  (should (equal (herdr-agent-session-terminal session) "t9"))
  (should (equal (herdr-agent-session-kind session) "eca-herdr-goatbetween"))
  (should (eq (herdr-agent-session-state session) 'attached))
  (should-not (herdr-agent-session-buffer session))
  (should (eq (gethash (herdr-agent-session-key session) herdr-agent--sessions) session))
  (should (equal awaited (list session)))
  (should (equal watched (list (list (herdr-agent-session-server session) "t9")))))

(ert-deftest gm/bagatelle-herdr-contract/chat-starts-without-a-terminal ()
  "Starting or resuming an ECA chat from herdr.el shows no terminal.
`herdr-agent-start' and `herdr-agent-resume' run the goatbetween and
attach nothing, and herdr.el still takes up the herdr tab's status
when it comes.  `herdr-attach-terminal' is how herdr.el comes to a terminal
backend (ghostel, vterm or eat): with no call to it, none is loaded."
  (dolist (start (list (lambda ()
                         (herdr-agent-start "eca-herdr-goatbetween" nil
                                            :project-root "/w"))
                       (lambda ()
                         (herdr-agent-resume "eca-herdr-goatbetween" nil "c1"
                                             :project-root "/w"))))
    (gm/bagatelle-herdr-contract-starting
      (gm/bagatelle-herdr-contract-check-chat-tab (funcall start) awaited watched)
      (should-not attached))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-chat-starts-without-a-terminal ()
  "The dashboard starts and resumes an ECA chat without a terminal too."
  (require 'herdr-status)
  (cl-letf (((symbol-function 'gm/bagatelle-goatbetween-chats-in)
             (lambda (_directory) '(("c2" "Fix the tests" (0 100)))))
            ((symbol-function 'completing-read)
             (lambda (_prompt collection &rest _)
               (car (all-completions "" collection)))))
    (dolist (resume '(nil t))
      (gm/bagatelle-herdr-contract-starting
        (gm/bagatelle-herdr-contract-check-chat-tab
         (herdr-status-new-agent "eca-herdr-goatbetween" "/w" nil resume)
         awaited watched)
        (should-not attached)))))

(ert-deftest gm/bagatelle-herdr-contract/other-harnesses-still-attach ()
  "Any other harness herdr.el starts still has its terminal attached."
  (gm/bagatelle-herdr-contract-starting
    (should-error (herdr-agent-start "claude" nil :project-root "/w" :wait nil))
    (should (equal attached '("t9")))
    (should-not watched)))

;;;; Visiting an ECA chat from the dashboard, on the real herdr.el

(defmacro gm/bagatelle-herdr-contract-dashboard (&rest body)
  "Run BODY in a real herdr.el dashboard drawn from the fixture `terminal-list'.
Its rows come from the fixture's terminals, t6 the goatbetween
labelled eca.chat=c1.  ECA counts as loaded, and its open chats are a buffer of id c1, bound
to `chat'.  `herdr-attach-terminal' attaches nothing and signals an
error; within BODY, `attached' lists the terminals herdr.el tried to
attach."
  (declare (indent 0) (debug t))
  `(progn
     (require 'herdr-status)
     (let ((attached nil)
           (chat (generate-new-buffer " *eca chat c1*"))
           (dashboard (generate-new-buffer " *herdr-status contract*")))
       (unwind-protect
           (gm/bagatelle-herdr-contract-with-core "terminal-list"
             (cl-letf (((default-value 'features) (cons 'eca-chat features))
                       ((symbol-function 'herdr-available-p) (lambda () t))
                       ((symbol-function 'herdr-agent-status) #'ignore)
                       ((symbol-function 'herdr-api-terminal-read)
                        (lambda (&rest _) '((text . ""))))
                       ((symbol-function 'gm/bagatelle-goatbetween--chat-buffers)
                        (lambda () (list chat)))
                       ((symbol-function 'herdr-attach-terminal)
                        (lambda (terminal &rest _)
                          (push terminal attached)
                          (error "No terminal should be attached"))))
               (with-current-buffer chat (setq-local eca-chat--id "c1"))
               (save-window-excursion
                 (with-current-buffer dashboard
                   (herdr-status-mode)
                   (herdr-status-refresh)
                   (switch-to-buffer dashboard)
                   ,@body))))
         (kill-buffer dashboard)
         (kill-buffer chat)))))

(defun gm/bagatelle-herdr-contract-goto-row (name)
  "Put point on the dashboard row of the agent NAME and return point."
  (goto-char (point-min))
  (should (re-search-forward (concat " " (regexp-quote name) "\\_>") nil t))
  (point))

(defun gm/bagatelle-herdr-contract-click (position)
  "Return a middle-button click event at POSITION in the selected window."
  (list 'mouse-2 (posn-at-point position)))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-shows-the-chat-buffer ()
  "RET, o and a click on an ECA chat's row show the chat's buffer.
The chat is found by the id of the herdr tab's eca.chat label, and no
terminal is attached."
  (dolist (visit (list (lambda (_point) (herdr-status-visit))
                       (lambda (_point) (herdr-status-visit-other-window))
                       (lambda (point)
                         (herdr-status-mouse-visit
                          (gm/bagatelle-herdr-contract-click point)))))
    (gm/bagatelle-herdr-contract-dashboard
      (delete-other-windows)
      (funcall visit (gm/bagatelle-herdr-contract-goto-row "chat"))
      (should (get-buffer-window chat))
      (should (eq (window-buffer (selected-window)) chat))
      (should-not attached))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-other-window-keeps-the-dashboard ()
  "Visiting in another window keeps the dashboard on screen."
  (gm/bagatelle-herdr-contract-dashboard
    (delete-other-windows)
    (gm/bagatelle-herdr-contract-goto-row "chat")
    (herdr-status-visit-other-window)
    (should (get-buffer-window dashboard))
    (should (eq (window-buffer (selected-window)) chat))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-chat-without-buffer-is-user-error ()
  "A chat with no open buffer is a user-error, and no terminal is attached."
  (gm/bagatelle-herdr-contract-dashboard
    (with-current-buffer chat (setq-local eca-chat--id "c2"))
    (gm/bagatelle-herdr-contract-goto-row "chat")
    (should-error (herdr-status-visit) :type 'user-error)
    (should-not attached)))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-claude-still-attaches ()
  "RET on a Claude row still attaches its terminal."
  (gm/bagatelle-herdr-contract-dashboard
    (gm/bagatelle-herdr-contract-goto-row "author")
    (should-error (herdr-status-visit))
    (should (equal attached '("t1")))))

;;;; Which harness the dashboard's n, N and r start, on the real herdr.el

(defmacro gm/bagatelle-herdr-contract-choosing (answer &rest body)
  "Run BODY in the fixture dashboard, the harness prompt answered by ANSWER.
ANSWER is a function of the prompt's default that returns the reply.
Within BODY, `asked' lists the defaults offered, newest first;
`started' lists (KIND . RESUME) for each agent herdr.el's dashboard
would start, KIND as `herdr-status-new-agent' takes it up, without
starting any; `menus' lists the harness each opening of the new-agent
menu starts from; and `terminals' counts the terminals opened."
  (declare (indent 1) (debug t))
  `(gm/bagatelle-herdr-contract-dashboard
     (let ((asked nil) (started nil) (menus nil) (terminals 0))
       (cl-letf (((symbol-function 'completing-read)
                  (lambda (_prompt _collection &optional _pred _match _initial _hist default)
                    (push default asked)
                    (funcall ,answer default)))
                 ((symbol-function 'herdr-status-new-agent)
                  (lambda (&optional kind _root _args resume &rest _)
                    (interactive)
                    (push (cons (or kind (herdr-status--new-harness)) resume) started)))
                 ((symbol-function 'herdr-status-new-menu)
                  (lambda ()
                    (interactive)
                    (push (plist-get (herdr-status--new-menu-scope) :harness) menus)))
                 ((symbol-function 'herdr-status-new-terminal)
                  (lambda (&optional _root) (interactive) (cl-incf terminals))))
         ,@body))))

(defun gm/bagatelle-herdr-contract-goto-terminals ()
  "Put point on the dashboard's row of the plain terminal `shell'."
  (gm/bagatelle-herdr-contract-goto-row "shell")
  (should (herdr-status--in-terminals-p)))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-n-asks-offering-eca ()
  "The n key asks for the harness from any row and from none, offering ECA."
  (dolist (row '("author" "chat" nil))
    (gm/bagatelle-herdr-contract-choosing #'identity
      (if row
          (gm/bagatelle-herdr-contract-goto-row row)
        (goto-char (point-min))
        (should-not (herdr-status-entry-at-point)))
      (call-interactively #'herdr-status-new)
      (should (equal asked '("eca-herdr-goatbetween")))
      (should (equal started '(("eca-herdr-goatbetween")))))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-n-takes-another-harness ()
  "Another harness typed at n's prompt is the one started."
  (gm/bagatelle-herdr-contract-choosing (lambda (_default) "codex")
    (gm/bagatelle-herdr-contract-goto-row "author")
    (call-interactively #'herdr-status-new)
    (should (equal started '(("codex"))))
    (should-not (equal (herdr-status--new-harness) "codex"))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-N-asks-then-opens-the-menu ()
  "N asks for the harness, offering ECA, then the menu starts from it."
  (gm/bagatelle-herdr-contract-choosing #'identity
    (gm/bagatelle-herdr-contract-goto-row "author")
    (call-interactively #'herdr-status-new-choosing)
    (should (equal asked '("eca-herdr-goatbetween")))
    (should (equal menus '("eca-herdr-goatbetween")))
    (should-not started))
  (gm/bagatelle-herdr-contract-choosing (lambda (_default) "codex")
    (call-interactively #'herdr-status-new-choosing)
    (should (equal menus '("codex")))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-r-asks-offering-the-row-s-harness ()
  "The r key asks for the harness, offering the row's, else ECA."
  (dolist (row '(("author" . "claude") ("coder" . "codex")
                 ("chat" . "eca-herdr-goatbetween") (nil . "eca-herdr-goatbetween")))
    (gm/bagatelle-herdr-contract-choosing #'identity
      (if (car row)
          (gm/bagatelle-herdr-contract-goto-row (car row))
        (goto-char (point-min)))
      (call-interactively #'herdr-status-resume)
      (should (equal asked (list (cdr row))))
      (should (equal started (list (cons (cdr row) t)))))))

(ert-deftest gm/bagatelle-herdr-contract/dashboard-terminals-are-not-asked ()
  "In the Terminals section, n and N open a terminal and ask nothing."
  (gm/bagatelle-herdr-contract-choosing #'identity
    (gm/bagatelle-herdr-contract-goto-terminals)
    (call-interactively #'herdr-status-new)
    (should (= terminals 1))
    (should-not asked)
    ;; N reads the terminal's worktree, as herdr.el has it, and no harness.
    (call-interactively #'herdr-status-new-choosing)
    (should (= terminals 2))
    (should-not (seq-intersection asked (mapcar #'car herdr-agent-harnesses)))
    (should-not started)
    (should-not menus)))

(provide 'bagatelle--eca-herdr-beads-herdr-contract-test)
;;; bagatelle--eca-herdr-beads-herdr-contract-test.el ends here
