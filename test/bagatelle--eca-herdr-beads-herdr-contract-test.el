;;; bagatelle--eca-herdr-beads-herdr-contract-test.el --- Contract tests against herdr.el  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; These tests pin what this package assumes about herdr.el: the fields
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
;; terminal-list.json is the default answer (live terminals only),
;; terminal-list-all.json the answer to `:all t'.
;;
;; Run with `task test', which first loads test/test-deps.el.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'herdr)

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
                   '("t1" "t2" "t3" "box/t1")))))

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

(provide 'bagatelle--eca-herdr-beads-herdr-contract-test)
;;; bagatelle--eca-herdr-beads-herdr-contract-test.el ends here
