;;; bagatelle--eca-herdr-beads-notify-test.el --- Tests for bagatelle--eca-herdr-beads-notify  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; Ported case for case from the Python hook's tests
;; (notify-attention_test.py).  The notifier is a fake that records its
;; calls: no notification is shown.  ECA is never loaded.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'seq)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-notify)

;; No test shows a real notification: a turn end in any test (the
;; pseudocode tests end turns too) reaches this notifier at most.
(setq gm/bagatelle-notify-function #'ignore)

;; ECA's chat variables, buffer-local as in ECA, so a test that sets
;; one in its temporary buffer leaves the others alone.
(defvar eca-chat-finished-hook nil)
(defvar-local eca-chat--title nil)
(defvar-local eca-chat--custom-title nil)

;; Ported case for case from the Python hook's tests
;; (notify-attention_test.py).  The notifier is a fake that records its
;; calls: no notification is shown.

(declare-function eca-chat-handle-ask-question "eca-chat" (session request params))

(defvar gm/bagatelle-notify-test-calls nil
  "The fake notifier's calls, oldest first, as (TITLE SUBTITLE BODY).")

(defmacro gm/bagatelle-notify-test-with-fake-notifier (&rest body)
  "Run BODY with a notifier that records its calls, and a fresh id list."
  (declare (indent 0))
  `(let ((gm/bagatelle-notify-test-calls nil)
         (gm/bagatelle-notify--notified-ids nil)
         (gm/bagatelle-notify-function
          (lambda (&rest args)
            (setq gm/bagatelle-notify-test-calls
                  (append gm/bagatelle-notify-test-calls (list args))))))
     ,@body))

(cl-defun gm/bagatelle-notify-test-run (&key (type "toolCallRun") (approval t)
                                             (name "shell_command") (server "eca")
                                             (arguments '(:command "ls"))
                                             (cwd "/tmp/") (id "call-1"))
  "Run the tool call hook on a tool call; return the notifier's calls.
The tool call has TYPE, ID, NAME, SERVER and ARGUMENTS, as ECA sends
them.  APPROVAL is ECA's `:manualApproval'; CWD is the chat buffer's
directory."
  (gm/bagatelle-notify-test-with-fake-notifier
    (let ((default-directory cwd))
      (gm/bagatelle-notify--on-tool-call
       'session
       (list :type type :id id :name name :server server
             :arguments arguments :manualApproval approval)))
    gm/bagatelle-notify-test-calls))

(defun gm/bagatelle-notify-test-text (calls)
  "Return all the arguments of CALLS in one string."
  (mapconcat (lambda (call) (string-join call " ")) calls " "))

;;;;; Gating

(ert-deftest gm/bagatelle-notify/ask-notifies ()
  (let ((calls (gm/bagatelle-notify-test-run :arguments '(:command "ls -l")
                                             :cwd "/Users/g/code/myproject/")))
    (should (string-search "shell_command" (gm/bagatelle-notify-test-text calls)))))

(ert-deftest gm/bagatelle-notify/allow-silent ()
  (should-not (gm/bagatelle-notify-test-run :approval nil)))

(ert-deftest gm/bagatelle-notify/deny-silent ()
  (should-not (gm/bagatelle-notify-test-run :type "toolCallRejected")))

(ert-deftest gm/bagatelle-notify/running-silent ()
  (should-not (gm/bagatelle-notify-test-run :type "toolCallRunning")))

;;;;; Message content

(ert-deftest gm/bagatelle-notify/ask-user-shows-question ()
  (let ((calls (gm/bagatelle-notify-test-run
                :name "ask_user" :arguments '(:question "Which database should I use?"))))
    (should (string-search "Which database should I use?"
                           (gm/bagatelle-notify-test-text calls)))))

(ert-deftest gm/bagatelle-notify/ask-user-hides-tool-name ()
  (let ((calls (gm/bagatelle-notify-test-run
                :name "ask_user" :arguments '(:question "Which database should I use?"))))
    (should calls)
    (should-not (string-search "ask_user" (gm/bagatelle-notify-test-text calls)))))

(ert-deftest gm/bagatelle-notify/shell-command-shows-command ()
  (should (string-search "shell_command: rm -rf /tmp/x"
                         (gm/bagatelle-notify-test-text
                          (gm/bagatelle-notify-test-run :arguments '(:command "rm -rf /tmp/x"))))))

(ert-deftest gm/bagatelle-notify/edit-file-shows-path ()
  (should (string-search "edit_file: /src/main.clj"
                         (gm/bagatelle-notify-test-text
                          (gm/bagatelle-notify-test-run :name "edit_file"
                                                        :arguments '(:path "/src/main.clj"))))))

(ert-deftest gm/bagatelle-notify/grep-shows-pattern ()
  (should (string-search "grep: foo.*bar"
                         (gm/bagatelle-notify-test-text
                          (gm/bagatelle-notify-test-run :name "grep"
                                                        :arguments '(:pattern "foo.*bar"))))))

(ert-deftest gm/bagatelle-notify/unknown-tool-shows-name ()
  (should (string-search "weird_tool"
                         (gm/bagatelle-notify-test-text
                          (gm/bagatelle-notify-test-run :name "weird_tool"
                                                        :arguments '(:whatever 1))))))

(ert-deftest gm/bagatelle-notify/mcp-tool-shows-server-slash-name ()
  (should (string-search "github/create_issue"
                         (gm/bagatelle-notify-test-text
                          (gm/bagatelle-notify-test-run :name "create_issue" :server "github"
                                                        :arguments nil)))))

(ert-deftest gm/bagatelle-notify/workspace-basename-in-subtitle ()
  (let ((calls (gm/bagatelle-notify-test-run :cwd "/Users/g/code/myproject/")))
    (should (equal (car calls) '("ECA" "myproject" "shell_command: ls")))))

;;;;; Escaping

(ert-deftest gm/bagatelle-notify/double-quotes-escaped ()
  (should (string-search "\\\"foo\\\""
                         (gm/bagatelle-notify--applescript-escape "Use \"foo\" or bar?"))))

(ert-deftest gm/bagatelle-notify/backslash-escaped ()
  (should (string-search "\\\\d" (gm/bagatelle-notify--applescript-escape "grep \\d foo"))))

(ert-deftest gm/bagatelle-notify/multiline-flattened ()
  (let ((escaped (gm/bagatelle-notify--applescript-escape "line one\nline two")))
    (should-not (string-search "\n" escaped))
    (should (string-search "line one" escaped))
    (should (string-search "line two" escaped))))

(ert-deftest gm/bagatelle-notify/long-body-truncated ()
  (let ((short (gm/bagatelle-notify--shorten (make-string 400 ?x))))
    (should (string-suffix-p "..." short))
    (should (<= (length short) (+ gm/bagatelle-notify-body-max 3)))))

(ert-deftest gm/bagatelle-notify/long-body-readable-length ()
  (should (< (length (gm/bagatelle-notify--shorten (make-string 400 ?x))) 300)))

;;;;; Robustness

(ert-deftest gm/bagatelle-notify/malformed-content-silent ()
  (gm/bagatelle-notify-test-with-fake-notifier
    (dolist (content '(nil "not a plist" [1 2] (:type)))
      (gm/bagatelle-notify--on-tool-call 'session content))
    (should-not gm/bagatelle-notify-test-calls))
  (should (equal (gm/bagatelle-notify-test-run :arguments "not a plist")
                 '(("ECA" "tmp" "shell_command")))))

(ert-deftest gm/bagatelle-notify/notifier-error-is-swallowed ()
  (let ((gm/bagatelle-notify--notified-ids nil)
        (gm/bagatelle-notify-function (lambda (&rest _) (error "Boom"))))
    (should-not (gm/bagatelle-notify--on-tool-call
                 'session '(:type "toolCallRun" :id "x" :name "grep" :manualApproval t)))))

(ert-deftest gm/bagatelle-notify/normal-notification-does-not-signal ()
  (should (gm/bagatelle-notify-test-run)))

(ert-deftest gm/bagatelle-notify/approval-and-name-from-one-event ()
  (should (string-search "shell_command: ls"
                         (gm/bagatelle-notify-test-text (gm/bagatelle-notify-test-run)))))

;;;;; Helpers

(ert-deftest gm/bagatelle-notify/shorten-collapses-whitespace ()
  (should (equal (gm/bagatelle-notify--shorten "  hello   world  ") "hello world")))

(ert-deftest gm/bagatelle-notify/shorten-no-truncation-when-short ()
  (should (equal (gm/bagatelle-notify--shorten "short text") "short text")))

(ert-deftest gm/bagatelle-notify/question-of-non-ask-user ()
  (should-not (gm/bagatelle-notify--question "shell_command" '(:command "ls"))))

(ert-deftest gm/bagatelle-notify/tool-summary-url-arg ()
  (should (equal (gm/bagatelle-notify--tool-summary "web_search" "eca" '(:url "https://example.com"))
                 "web_search: https://example.com")))

;;;;; In Emacs: questions, one notification per tool call, osascript

(ert-deftest gm/bagatelle-notify/ask-question-notifies-with-question ()
  (gm/bagatelle-notify-test-with-fake-notifier
    (cl-letf (((symbol-function 'eca--session-workspace-folders)
               (lambda (_session) '("/Users/g/code/myproject"))))
      (gm/bagatelle-notify--on-ask-question
       'session 'request '(:chatId "c" :question "Ship it?" :toolCallId "q-1")))
    (should (equal gm/bagatelle-notify-test-calls '(("ECA" "myproject" "Ship it?"))))))

(ert-deftest gm/bagatelle-notify/one-notification-per-tool-call ()
  (gm/bagatelle-notify-test-with-fake-notifier
    (let ((default-directory "/tmp/"))
      (gm/bagatelle-notify--on-tool-call
       'session '(:type "toolCallRun" :id "q-1" :name "ask_user" :server "eca"
                  :arguments (:question "Ship it?") :manualApproval t)))
    (gm/bagatelle-notify--on-ask-question
     'session 'request '(:chatId "c" :question "Ship it?" :toolCallId "q-1"))
    (should (= (length gm/bagatelle-notify-test-calls) 1))))

(ert-deftest gm/bagatelle-notify/osascript-script-has-sound ()
  (should (equal (gm/bagatelle-notify--osascript-script "ECA" "proj" "say \"hi\"")
                 "display notification \"say \\\"hi\\\"\" with title \"ECA\" subtitle \"proj\" sound name \"Morse\""))
  (let ((gm/bagatelle-notify-sound nil))
    (should-not (string-search "sound" (gm/bagatelle-notify--osascript-script "ECA" "p" "b")))))

(ert-deftest gm/bagatelle-notify/osascript-is-asynchronous ()
  (let (command)
    (cl-letf (((symbol-function 'make-process)
               (lambda (&rest args) (setq command (plist-get args :command)) nil))
              ((symbol-function 'call-process)
               (lambda (&rest _) (error "Must not wait for osascript"))))
      (gm/bagatelle-notify-osascript "ECA" "proj" "body"))
    (should (equal (seq-take command 2) '("osascript" "-e")))))

(ert-deftest gm/bagatelle-notify/missing-osascript-is-swallowed ()
  (let ((gm/bagatelle-notify--notified-ids nil)
        (gm/bagatelle-notify-function #'gm/bagatelle-notify-osascript))
    (cl-letf (((symbol-function 'make-process)
               (lambda (&rest _) (signal 'file-missing '("Searching for program" "osascript")))))
      (should-not (gm/bagatelle-notify--send "x" "proj" "body")))))

(ert-deftest gm/bagatelle-notify/wired-to-eca-once-eca-chat-loads ()
  (gm/bagatelle-notify-test-with-fake-notifier
    (cl-letf (((symbol-function 'eca-chat-handle-ask-question) (lambda (&rest _) :async)))
      (provide 'eca-chat)
      (should (memq #'gm/bagatelle-notify--on-tool-call
                    (default-value 'eca-chat-tool-call-functions)))
      (should (eq (eca-chat-handle-ask-question 'session 'request '(:question "Q?")) :async))
      (should (equal (mapcar #'last gm/bagatelle-notify-test-calls) '(("Q?")))))))

;;;;; The end of a turn

(defvar-local eca-chat--chat-loading nil)

(defmacro gm/bagatelle-notify-test-with-chat (spec &rest body)
  "Run BODY in a fake chat buffer, with a fake notifier.
SPEC is (&key MODE FOCUSED SHOWN STATUS TITLE): the value of
`gm/bagatelle-notify-on-finish', whether Emacs has the focus, whether
the chat is shown, what `eca-chat-status' returns (default `idle') and
the chat's title.  The chat's folder is /Users/g/code/myproject/.
ECA's `eca-chat--set-chat-loading' exists (it does nothing)."
  (declare (indent 1))
  (let ((mode (plist-get spec :mode))
        (focused (plist-get spec :focused))
        (shown (plist-get spec :shown))
        (status (or (plist-get spec :status) ''idle))
        (title (plist-get spec :title)))
    `(gm/bagatelle-notify-test-with-fake-notifier
       (let ((gm/bagatelle-notify-on-finish ,(or mode ''always)))
         (cl-letf (((symbol-function 'gm/bagatelle-notify--emacs-focused-p)
                    (lambda () ,focused))
                   ((symbol-function 'gm/bagatelle-notify--chat-shown-p)
                    (lambda (_buffer) ,shown))
                   ((symbol-function 'eca-chat-status)
                    (lambda (_buffer) ,status))
                   ((symbol-function 'eca-chat--set-chat-loading) #'ignore))
           (with-temp-buffer
             (setq default-directory "/Users/g/code/myproject/")
             (setq eca-chat--title ,title)
             ,@body))))))

(defun gm/bagatelle-notify-test-turn (&optional stop)
  "Run one turn in the current chat buffer, as ECA does.
With STOP, the user stops it.  Return the notifier's calls so far."
  (gm/bagatelle-notify--on-set-chat-loading 'session t)
  (setq eca-chat--chat-loading t)
  (when stop
    (gm/bagatelle-notify--on-set-chat-loading 'session 'stopping)
    (setq eca-chat--chat-loading 'stopping))
  (gm/bagatelle-notify--on-set-chat-loading 'session nil)
  (setq eca-chat--chat-loading nil)
  (gm/bagatelle-notify--on-finished)
  gm/bagatelle-notify-test-calls)

(ert-deftest gm/bagatelle-notify/finish-table ()
  "Each mode, with Emacs focused or not and the chat shown or not."
  (pcase-dolist (`(,mode ,focused ,shown ,wanted)
                 '((off        t   t   nil) (off        t   nil nil)
                   (off        nil t   nil) (off        nil nil nil)
                   (background t   t   nil) (background t   nil nil)
                   (background nil t   t)   (background nil nil t)
                   (hidden     t   t   nil) (hidden     t   nil t)
                   (hidden     nil t   nil) (hidden     nil nil t)
                   (always     t   t   t)   (always     t   nil t)
                   (always     nil t   t)   (always     nil nil t)))
    (should (eq (and (gm/bagatelle-notify--finish-wanted-p mode focused shown) t)
                wanted))
    (should (eq (and (gm/bagatelle-notify-test-with-chat
                         (:mode mode :focused focused :shown shown)
                       (gm/bagatelle-notify-test-turn))
                     t)
                wanted))))

(ert-deftest gm/bagatelle-notify/finish-default-is-background ()
  (should (eq (default-value 'gm/bagatelle-notify-on-finish) 'background)))

(ert-deftest gm/bagatelle-notify/finish-message-with-title ()
  (gm/bagatelle-notify-test-with-chat (:title "Fix the parser")
    (should (equal (gm/bagatelle-notify-test-turn)
                   '(("ECA" "myproject" "Finished: Fix the parser"))))))

(ert-deftest gm/bagatelle-notify/finish-message-without-title ()
  (gm/bagatelle-notify-test-with-chat ()
    (should (equal (gm/bagatelle-notify-test-turn) '(("ECA" "myproject" "Finished"))))))

(ert-deftest gm/bagatelle-notify/finish-message-one-line-and-cut ()
  (gm/bagatelle-notify-test-with-chat (:title (concat "two\nlines " (make-string 400 ?x)))
    (let ((body (nth 2 (car (gm/bagatelle-notify-test-turn)))))
      (should (string-prefix-p "Finished: two lines x" body))
      (should (string-suffix-p "..." body))
      (should (= (length body) (+ gm/bagatelle-notify-body-max 3))))))

(ert-deftest gm/bagatelle-notify/finish-custom-title-wins ()
  (gm/bagatelle-notify-test-with-chat (:title "Old")
    (setq eca-chat--custom-title "Mine")
    (should (equal (nth 2 (car (gm/bagatelle-notify-test-turn))) "Finished: Mine"))))

(ert-deftest gm/bagatelle-notify/finish-stopped-turn-is-silent ()
  (gm/bagatelle-notify-test-with-chat ()
    (should-not (gm/bagatelle-notify-test-turn 'stop))
    (should (= (length (gm/bagatelle-notify-test-turn)) 1))))

(ert-deftest gm/bagatelle-notify/finish-late-stop-does-not-silence-next-turn ()
  "ECA's safety timer can clear a stop without running the hook."
  (gm/bagatelle-notify-test-with-chat ()
    (gm/bagatelle-notify--on-set-chat-loading 'session t)
    (setq eca-chat--chat-loading 'stopping)
    (gm/bagatelle-notify--on-set-chat-loading 'session nil)
    (setq eca-chat--chat-loading nil)
    (should (= (length (gm/bagatelle-notify-test-turn)) 1))))

(ert-deftest gm/bagatelle-notify/finish-silent-when-a-queued-prompt-starts ()
  (gm/bagatelle-notify-test-with-chat (:status 'running)
    (should-not (gm/bagatelle-notify-test-turn))))

(ert-deftest gm/bagatelle-notify/finish-once-per-turn ()
  (gm/bagatelle-notify-test-with-chat ()
    (gm/bagatelle-notify-test-turn)
    (gm/bagatelle-notify--on-finished)
    (should (= (length gm/bagatelle-notify-test-calls) 1))
    (gm/bagatelle-notify-test-turn)
    (should (= (length gm/bagatelle-notify-test-calls) 2))))

(ert-deftest gm/bagatelle-notify/finish-after-approval-of-same-turn ()
  "An approval and the end of the same turn are two notifications."
  (gm/bagatelle-notify-test-with-chat ()
    (gm/bagatelle-notify--on-set-chat-loading 'session t)
    (setq eca-chat--chat-loading t)
    (gm/bagatelle-notify--on-tool-call
     'session '(:type "toolCallRun" :id "c-1" :name "shell_command" :server "eca"
                :arguments (:command "ls") :manualApproval t))
    (gm/bagatelle-notify--on-set-chat-loading 'session nil)
    (setq eca-chat--chat-loading nil)
    (gm/bagatelle-notify--on-finished)
    (should (equal (mapcar #'last gm/bagatelle-notify-test-calls)
                   '(("shell_command: ls") ("Finished"))))))

(ert-deftest gm/bagatelle-notify/finish-nil-notifier-is-silent ()
  (gm/bagatelle-notify-test-with-chat ()
    (let ((gm/bagatelle-notify-function nil))
      (should-not (gm/bagatelle-notify-test-turn)))))

(ert-deftest gm/bagatelle-notify/finish-failing-notifier-is-swallowed ()
  (gm/bagatelle-notify-test-with-chat ()
    (let ((gm/bagatelle-notify-function (lambda (&rest _) (error "Boom"))))
      (should-not (gm/bagatelle-notify-test-turn)))))

(ert-deftest gm/bagatelle-notify/emacs-focused-p ()
  (pcase-dolist (`(,states ,focused)
                 '(((nil t) t) ((t) t) ((unknown t) t)
                   ((nil nil) nil) ((unknown) nil) ((nil unknown) nil) (() nil)))
    (let ((frames (number-sequence 1 (length states))))
      (cl-letf (((symbol-function 'frame-list) (lambda () frames))
                ((symbol-function 'frame-focus-state)
                 (lambda (frame) (nth (1- frame) states))))
        (should (eq (and (gm/bagatelle-notify--emacs-focused-p) t) focused))))))

(ert-deftest gm/bagatelle-notify/chat-shown-p ()
  (with-temp-buffer
    (should-not (gm/bagatelle-notify--chat-shown-p (current-buffer)))
    (save-window-excursion
      (switch-to-buffer (current-buffer))
      (should (gm/bagatelle-notify--chat-shown-p (current-buffer))))))

(ert-deftest gm/bagatelle-notify/finish-wired-to-eca-once-eca-chat-loads ()
  (provide 'eca-chat)
  (should (memq #'gm/bagatelle-notify--on-finished (default-value 'eca-chat-finished-hook)))
  (should (advice-member-p #'gm/bagatelle-notify--on-set-chat-loading
                           'eca-chat--set-chat-loading)))

(provide 'bagatelle--eca-herdr-beads-notify-test)
;;; bagatelle--eca-herdr-beads-notify-test.el ends here
