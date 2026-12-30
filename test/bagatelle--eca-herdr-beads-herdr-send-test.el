;;; bagatelle--eca-herdr-beads-herdr-send-test.el --- Tests for bagatelle--eca-herdr-beads-herdr-send  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; The tests of bagatelle--eca-herdr-beads-herdr-send.el: listing,
;; picking and sending to herdr agents.  herdr.el's public functions are
;; stubbed, and ECA is never loaded.

;;; Code:

(require 'ert)
(require 'cl-lib)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-herdr-send)

;; Layer 1: herdr.el's public functions are stubbed
;; (`herdr-agent-sessions', `herdr-read-agent', `herdr-agent-prompt'); no
;; core is reached.  The contract tests call the real ones.

(defconst gm/bagatelle-herdr-test-sessions
  '(((kind . "herdr") (server_key . "/s.sock") (terminal_id . "t1") (agent . "claude") (name . "author"))
    ((kind . "herdr") (server_key . "/s.sock") (terminal_id . "t2") (agent . "codex") (name . "coder"))
    ((kind . "herdr") (server_key . "/s.sock") (terminal_id . "t3") (agent . "claude-code") (name . "lookalike"))
    ((kind . "herdr") (server_key . "/s.sock") (terminal_id . "t4") (agent . "eca-herdr-goatbetween") (name . "chat"))
    ((kind . "herdr") (server_key . "/s.sock") (terminal_id . "box/t1") (agent . "claude") (name . "far")))
  "What the stubbed `herdr-agent-sessions' answers.")

(defvar gm/bagatelle-herdr-test-calls nil
  "The stubs' calls, oldest first, as (FUNCTION . ARGS).")

(defmacro gm/bagatelle-herdr-test-with-stubs (sessions pick &rest body)
  "Run BODY with herdr.el's public functions stubbed.
`herdr-agent-sessions' answers SESSIONS, `herdr-read-agent' returns
the result of calling PICK with its entries, and `herdr-agent-prompt'
is recorded only.  Every call goes to `gm/bagatelle-herdr-test-calls'."
  (declare (indent 2))
  `(let ((gm/bagatelle-herdr-test-calls nil))
     (cl-letf (((symbol-function 'herdr-agent-sessions)
                (lambda () (copy-tree ,sessions)))
               ((symbol-function 'herdr-read-agent)
                (lambda (prompt &optional entries local)
                  (setq gm/bagatelle-herdr-test-calls
                        (append gm/bagatelle-herdr-test-calls
                                (list (list 'herdr-read-agent prompt entries local))))
                  (funcall ,pick entries)))
               ((symbol-function 'herdr-agent-prompt)
                (lambda (target text)
                  (setq gm/bagatelle-herdr-test-calls
                        (append gm/bagatelle-herdr-test-calls
                                (list (list 'herdr-agent-prompt target text)))))))
       ,@body)))

(defun gm/bagatelle-herdr-test-ids (entries)
  "Return the `terminal_id' of each of ENTRIES."
  (mapcar (lambda (entry) (alist-get 'terminal_id entry)) entries))

(ert-deftest gm/bagatelle-herdr-agents/every-agent ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (should (equal (gm/bagatelle-herdr-test-ids (gm/bagatelle-herdr-agents))
                   '("t1" "t2" "t3" "t4" "box/t1")))))

(ert-deftest gm/bagatelle-herdr-agents/none ()
  (gm/bagatelle-herdr-test-with-stubs nil #'car
    (should-not (gm/bagatelle-herdr-agents))))

(ert-deftest gm/bagatelle-herdr-read-agent/offers-every-agent ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions
      (lambda (e) (nth 3 e))
    (let ((entry (gm/bagatelle-herdr-read-agent)))
      (should (equal (alist-get 'agent entry) "eca-herdr-goatbetween"))
      (pcase-let ((`(,fn ,prompt ,entries ,local) (car gm/bagatelle-herdr-test-calls)))
        (should (eq fn 'herdr-read-agent))
        (should (equal prompt "Agent: "))
        (should (equal (gm/bagatelle-herdr-test-ids entries) '("t1" "t2" "t3" "t4" "box/t1")))
        (should-not local)))))

(ert-deftest gm/bagatelle-herdr-read-agent/prompt ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (gm/bagatelle-herdr-read-agent "Which? ")
    (should (equal (nth 1 (car gm/bagatelle-herdr-test-calls)) "Which? "))))

(ert-deftest gm/bagatelle-herdr-read-agent/none-is-user-error ()
  (gm/bagatelle-herdr-test-with-stubs nil #'car
    (should-error (gm/bagatelle-herdr-read-agent) :type 'user-error)
    (should-not gm/bagatelle-herdr-test-calls)))

(ert-deftest gm/bagatelle-herdr-send/an-eca-chat ()
  "An ECA chat's goatbetween is sent to like any agent."
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (should (equal (gm/bagatelle-herdr-send "hello" (nth 3 gm/bagatelle-herdr-test-sessions))
                   "Sent to chat"))
    (should (equal gm/bagatelle-herdr-test-calls
                   '((herdr-agent-prompt ("/s.sock" . "t4") "hello"))))))

(ert-deftest gm/bagatelle-herdr-send/old-name-still-works ()
  (should (eq (indirect-function 'gm/bagatelle-herdr-send-claude)
              (indirect-function 'gm/bagatelle-herdr-send))))

(ert-deftest gm/bagatelle-herdr-send/prompts-the-entry ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (let ((entry (nth 4 gm/bagatelle-herdr-test-sessions)))
      (should (equal (gm/bagatelle-herdr-send "hello" entry) "Sent to far"))
      (should (equal gm/bagatelle-herdr-test-calls
                     '((herdr-agent-prompt ("/s.sock" . "box/t1") "hello")))))))

(ert-deftest gm/bagatelle-herdr-send/error-is-not-sent ()
  "When `herdr-agent-prompt' fails, the error reaches the caller: no `Sent to'."
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (let ((sent nil))
      (cl-letf (((symbol-function 'herdr-agent-prompt)
                 (lambda (&rest _) (signal 'herdr-error '("t1 is blocked"))))
                ((symbol-function 'message)
                 (lambda (&rest args) (setq sent (apply #'format args)))))
        (should-error (gm/bagatelle-herdr-send "hi" (car gm/bagatelle-herdr-test-sessions))
                      :type 'herdr-error))
      (should-not sent))))

(ert-deftest gm/bagatelle-herdr-send/reads-the-agent-without-entry ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (gm/bagatelle-herdr-send "hi")
    (should (equal (mapcar #'car gm/bagatelle-herdr-test-calls)
                   '(herdr-read-agent herdr-agent-prompt)))
    (should (equal (cdr (nth 1 gm/bagatelle-herdr-test-calls))
                   '(("/s.sock" . "t1") "hi")))))

(ert-deftest gm/bagatelle-herdr-send/blank-text-is-user-error ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (should-error (gm/bagatelle-herdr-send " \n") :type 'user-error)
    (should-not gm/bagatelle-herdr-test-calls)))

(ert-deftest gm/bagatelle-herdr-send/interactive-sends-the-region ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (with-temp-buffer
      (insert "one two three")
      (transient-mark-mode 1)
      (set-mark 5) (goto-char 8)
      (cl-letf (((symbol-function 'read-from-minibuffer) (lambda (&rest _) (error "Read"))))
        (call-interactively #'gm/bagatelle-herdr-send)))
    (should (equal (car (last gm/bagatelle-herdr-test-calls))
                   '(herdr-agent-prompt ("/s.sock" . "t1") "two")))))

(ert-deftest gm/bagatelle-herdr-send/interactive-reads-without-region ()
  (gm/bagatelle-herdr-test-with-stubs gm/bagatelle-herdr-test-sessions #'car
    (with-temp-buffer
      (deactivate-mark)
      (cl-letf (((symbol-function 'read-from-minibuffer)
                 (lambda (_prompt _initial keymap &rest _)
                   (should (eq keymap gm/bagatelle-herdr--text-map))
                   "typed")))
        (call-interactively #'gm/bagatelle-herdr-send)))
    (should (equal (car (last gm/bagatelle-herdr-test-calls))
                   '(herdr-agent-prompt ("/s.sock" . "t1") "typed")))))

(defun gm/bagatelle-herdr-test-ret (contents)
  "Press RET in a minibuffer stand-in holding CONTENTS.
Return (EXITED . MESSAGE): whether it exited, and the message shown."
  (let ((exited nil) (shown nil))
    (with-temp-buffer
      (insert contents)
      (use-local-map gm/bagatelle-herdr--text-map)
      (cl-letf (((symbol-function 'exit-minibuffer) (lambda () (setq exited t)))
                ((symbol-function 'minibuffer-message)
                 (lambda (&rest args) (setq shown (apply #'format args)))))
        (call-interactively (keymap-lookup nil "RET"))))
    (cons exited shown)))

(ert-deftest gm/bagatelle-herdr-send/minibuffer-refuses-blank-text ()
  "RET on blank text keeps the minibuffer open and says so."
  (should (equal (gm/bagatelle-herdr-test-ret "") '(nil . " [Nothing to send]")))
  (should (equal (gm/bagatelle-herdr-test-ret " \n\t") '(nil . " [Nothing to send]"))))

(ert-deftest gm/bagatelle-herdr-send/minibuffer-takes-text ()
  "RET on text exits the minibuffer, and \\`C-j' does the same."
  (should (equal (gm/bagatelle-herdr-test-ret "hi") '(t . nil)))
  (should (eq (keymap-lookup gm/bagatelle-herdr--text-map "C-j")
              #'gm/bagatelle-herdr--exit-unless-blank))
  (should (eq (keymap-lookup gm/bagatelle-herdr--text-map "C-g") #'abort-minibuffers)))

(provide 'bagatelle--eca-herdr-beads-herdr-send-test)
;;; bagatelle--eca-herdr-beads-herdr-send-test.el ends here
