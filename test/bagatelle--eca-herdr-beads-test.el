;;; bagatelle--eca-herdr-beads-test.el --- Tests for bagatelle--eca-herdr-beads-herdr  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; The tests of bagatelle--eca-herdr-beads-herdr.el: sending to herdr
;; agents and the goatbetween harness.  herdr.el's public functions are
;; stubbed, and ECA is never loaded.  The tests of the other feature
;; files are in test/bagatelle--eca-herdr-beads-<feature>-test.el.

;;; Code:

(require 'ert)
(require 'cl-lib)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads)
(require 'bagatelle--eca-herdr-beads-herdr)

;;;; herdr (bagatelle--eca-herdr-beads-herdr.el)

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

;;;; The goatbetween harness

(ert-deftest gm/bagatelle-herdr-goatbetween-harness/registered ()
  "herdr.el knows the goatbetween as a harness that starts and resumes ECA chats."
  (let ((harness (cdr (assoc "eca-herdr-goatbetween" herdr-agent-harnesses))))
    (should (equal (plist-get harness :label) "ECA"))
    (should (equal (plist-get harness :arguments) '((start "--new") (resume :reference))))
    (should (eq (plist-get harness :sessions) #'gm/bagatelle-herdr-resumable-chats)))
  (should (equal (cdr (assoc "eca" herdr-agent-app-kinds)) "eca-herdr-goatbetween")))

(ert-deftest gm/bagatelle-herdr-goatbetween-harness/started-without-waiting ()
  "herdr.el starts a goatbetween with :wait nil and :attach nil.
Other harnesses start as asked.  The goatbetween reports nothing until
this Emacs gave it its chat, so herdr.el must not hold Emacs until the
first report; and the chat is already an Emacs buffer, so no terminal
shows the herdr tab."
  (let (calls)
    ;; Innermost (depth 100), so this package's advice runs around it.
    (advice-add 'herdr-agent-start-session :override
                (lambda (kind _name &rest args) (push (list kind args) calls))
                '((name . gm/bagatelle-herdr-test-record) (depth . 100)))
    (unwind-protect
        (progn
          (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("--new"))
          (herdr-agent-start-session "claude" nil :args '("x") :wait t :attach t))
      (advice-remove 'herdr-agent-start-session 'gm/bagatelle-herdr-test-record))
    (should (equal (reverse calls)
                   '(("eca-herdr-goatbetween" (:args ("--new") :wait nil :attach nil))
                     ("claude" (:args ("x") :wait t :attach t)))))))

(defun gm/bagatelle-herdr-test-chat-entry (&optional chat-id)
  "Return the entry of a goatbetween labelled eca.chat=CHAT-ID.
With CHAT-ID nil, the herdr tab has no eca.chat label."
  `((terminal_id . "t6") (server_key . "/s.sock") (agent . "eca-herdr-goatbetween")
    (name . "chat")
    (tokens . ,(and chat-id `((eca.chat . ,chat-id))))))

(ert-deftest gm/bagatelle-herdr-show-chat/hooked-before-herdr-agent ()
  "herdr.el asks this package first how to show an entry.
`herdr-agent-attach-entry' would otherwise claim a goatbetween
and attach it as a terminal."
  (let ((hook (default-value 'herdr-attach-functions)))
    (should (memq #'gm/bagatelle-herdr--show-chat hook))
    (should (< (seq-position hook #'gm/bagatelle-herdr--show-chat)
               (seq-position hook #'herdr-agent-attach-entry)))))

(ert-deftest gm/bagatelle-herdr-show-chat/shows-the-chat-by-id ()
  "An ECA entry shows the chat buffer its eca.chat label names."
  (let ((chat (generate-new-buffer " *chat c1*"))
        asked)
    (unwind-protect
        (cl-letf (((default-value 'features) (cons 'eca-chat features))
                  ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id)
                   (lambda (id) (push id asked) (and (equal id "c1") chat))))
          (save-window-excursion
            (should (eq (gm/bagatelle-herdr--show-chat
                         (gm/bagatelle-herdr-test-chat-entry "c1"))
                        chat))
            (should (eq (window-buffer (selected-window)) chat)))
          (should (equal asked '("c1"))))
      (kill-buffer chat))))

(ert-deftest gm/bagatelle-herdr-show-chat/keeps-herdr-display-action ()
  "A display action herdr.el binds decides where the chat goes.
`herdr-toggle-agent' binds one that shows nothing, then shows the
buffer itself."
  (let ((chat (generate-new-buffer " *chat c1*")))
    (unwind-protect
        (cl-letf (((default-value 'features) (cons 'eca-chat features))
                  ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id)
                   (lambda (_id) chat)))
          (save-window-excursion
            (let ((herdr-display-buffer-action
                   '(display-buffer-no-window (allow-no-window . t))))
              (should (eq (gm/bagatelle-herdr--show-chat
                           (gm/bagatelle-herdr-test-chat-entry "c1"))
                          chat)))
            (should-not (get-buffer-window chat t))))
      (kill-buffer chat))))

(ert-deftest gm/bagatelle-herdr-show-chat/no-label-or-buffer-is-user-error ()
  "With no eca.chat label, or no open chat of that id, nothing is shown.
Nor with ECA not loaded.  No terminal is attached instead: the error
says why."
  (cl-letf (((default-value 'features) (cons 'eca-chat features))
                  ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id) #'ignore))
    (should (string-match-p
             "no eca\\.chat label"
             (cadr (should-error (gm/bagatelle-herdr--show-chat
                                  (gm/bagatelle-herdr-test-chat-entry))
                                 :type 'user-error))))
    (should (string-match-p
             "c9.*no open buffer"
             (cadr (should-error (gm/bagatelle-herdr--show-chat
                                  (gm/bagatelle-herdr-test-chat-entry "c9"))
                                 :type 'user-error)))))
  (cl-letf (((default-value 'features) (remq 'eca-chat features)))
    (should-error (gm/bagatelle-herdr--show-chat (gm/bagatelle-herdr-test-chat-entry "c1"))
                  :type 'user-error)))

(ert-deftest gm/bagatelle-herdr-show-chat/other-harnesses-are-left-alone ()
  "Any other entry is left to herdr.el."
  (should-not (gm/bagatelle-herdr--show-chat
               '((terminal_id . "t1") (agent . "claude")
                 (tokens . ((eca.chat . "c1")))))))

;;;; Going to a chat started or resumed from herdr.el

(defmacro gm/bagatelle-herdr-test-with-core (answer &rest body)
  "Run BODY with a made-up herdr-core and timers that wait to be run.
Timers go to the list `timers' and requests made with
`herdr-request-async' to `requests'.  None runs until BODY calls
\(pump): it runs the waiting timers, then answers each waiting request
with (funcall ANSWER METHOD PARAMS), (ok . RESULT) or (error . ERROR).
Each request must go to /s.sock.  `herdr-agent-start-session' starts a
session of terminal t9 on /s.sock.  The open chats are a buffer of id
c1, bound to `chat'; `shown' lists the buffers shown and `messages' the
messages, newest first."
  (declare (indent 1) (debug t))
  `(let ((timers nil) (requests nil) (shown nil) (messages nil)
         (answer ,answer)
         (chat (generate-new-buffer " *chat c1*")))
     (unwind-protect
         (cl-letf (((default-value 'features) (cons 'eca-chat features))
                   ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id)
                    (lambda (id) (and (equal id "c1") chat)))
                   ((symbol-function 'pop-to-buffer)
                    (lambda (buffer &rest _) (push buffer shown) buffer))
                   ((symbol-function 'message)
                    (lambda (format &rest args)
                      (push (apply #'format-message format args) messages)))
                   ((symbol-function 'run-with-timer)
                    (lambda (_secs _repeat function &rest args)
                      (setq timers (append timers (list (cons function args))))))
                   ((symbol-function 'herdr-request-async)
                    (lambda (method params callback &optional errback _timeout)
                      (setq requests (append requests
                                             (list (list method params callback errback
                                                         herdr-socket-path)))))))
           (advice-add 'herdr-agent-start-session :override
                       (lambda (kind name &rest _)
                         (herdr-agent--make-session :server "/s.sock" :terminal "t9"
                                                    :kind kind :name name :state 'attached))
                       '((name . gm/bagatelle-herdr-test-start) (depth . 100)))
           (unwind-protect
               (cl-flet ((pump ()
                           (let ((due timers))
                             (setq timers nil)
                             (dolist (timer due) (apply (car timer) (cdr timer))))
                           (let ((due requests))
                             (setq requests nil)
                             (pcase-dolist (`(,method ,params ,callback ,errback ,socket) due)
                               (should (equal socket "/s.sock"))
                               (pcase (funcall answer method params)
                                 (`(ok . ,result) (funcall callback result))
                                 (`(error . ,err) (funcall errback err)))))))
                 ,@body)
             (advice-remove 'herdr-agent-start-session 'gm/bagatelle-herdr-test-start)))
       (kill-buffer chat))))

(defun gm/bagatelle-herdr-test-tab (&rest fields)
  "Return the `terminal.get' answer of herdr tab t9 with FIELDS.
FIELDS is a plist: :labels (an alist) and :state (default \"live\")."
  `((address . "t9") (argv . ("eca-herdr-goatbetween" "--new"))
    (state . ,(or (plist-get fields :state) "live"))
    (labels . ,(plist-get fields :labels))))

(defun gm/bagatelle-herdr-test-starts ()
  "Return the ways herdr.el starts and resumes an ECA chat, as functions."
  (list (lambda () (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("--new")))
        (lambda () (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("c1")))))

(ert-deftest gm/bagatelle-herdr-start-chat/shows-the-chat-without-holding-emacs ()
  "Starting or resuming an ECA chat shows its buffer once the herdr tab has it.
The start returns at once: herdr-core is asked nothing until a timer
runs, and each look waits for no answer.  A herdr tab not labelled yet
is looked at again."
  (dolist (start (gm/bagatelle-herdr-test-starts))
    (let ((looks 0))
      (gm/bagatelle-herdr-test-with-core
          (lambda (method params)
            (should (equal method "terminal.get"))
            (should (equal params '((terminal . "t9"))))
            (cl-incf looks)
            (cons 'ok (if (< looks 2)
                          (gm/bagatelle-herdr-test-tab)
                        (gm/bagatelle-herdr-test-tab :labels '((eca.chat . "c1"))))))
        (funcall start)
        (should (= (length timers) 1))
        (should-not requests)
        (should-not shown)
        (dotimes (_ 4) (pump))
        (should (= looks 2))
        (should (equal shown (list chat)))
        (should-not timers)
        (should-not messages)))))

(ert-deftest gm/bagatelle-herdr-start-chat/a-refusal-says-why ()
  "A goatbetween that ends before it has a chat shows what it printed.
As when a resumed chat has a herdr tab already, or no ECA session holds
the folder of a new chat.  No chat is shown."
  (dolist (why '("eca-herdr-goatbetween: this chat already has herdr tab t1p0"
                 "eca-herdr-goatbetween: could not create a new chat: No ECA session holds /w/"))
    (dolist (start (gm/bagatelle-herdr-test-starts))
      (gm/bagatelle-herdr-test-with-core
          (lambda (method _params)
            (pcase method
              ("terminal.get" (cons 'ok (gm/bagatelle-herdr-test-tab :state "finished")))
              ("terminal.read" (cons 'ok `((text . ,(concat "\e]2;ECA\a\n" why "\n\n\n")))))))
        (funcall start)
        (dotimes (_ 3) (pump))
        (should-not shown)
        (should (equal messages (list why)))
        (should-not timers)
        (should-not requests)))))

(ert-deftest gm/bagatelle-herdr-start-chat/a-silent-end-or-no-chat-in-time ()
  "A herdr tab that ends saying nothing, or still has no chat after
`gm/bagatelle-herdr-chat-start-seconds', is said so."
  (gm/bagatelle-herdr-test-with-core
      (lambda (method _params)
        (pcase method
          ("terminal.get" (cons 'ok (gm/bagatelle-herdr-test-tab :state "finished")))
          ("terminal.read" (cons 'error '(herdr-error "gone")))))
    (funcall (car (gm/bagatelle-herdr-test-starts)))
    (dotimes (_ 3) (pump))
    (should (string-match-p "t9 ended before it had an ECA chat" (car messages))))
  (let ((gm/bagatelle-herdr-chat-start-seconds 0))
    (gm/bagatelle-herdr-test-with-core
        (lambda (_method _params) (cons 'ok (gm/bagatelle-herdr-test-tab)))
      (funcall (car (gm/bagatelle-herdr-test-starts)))
      (dotimes (_ 3) (pump))
      (should-not shown)
      (should-not timers)
      (should (string-match-p "t9 has no ECA chat after 0s" (car messages))))))

(ert-deftest gm/bagatelle-herdr-start-chat/a-failed-look-looks-again ()
  "When herdr-core does not answer a look, the next timer looks again."
  (let ((looks 0))
    (gm/bagatelle-herdr-test-with-core
        (lambda (_method _params)
          (if (< (cl-incf looks) 2)
              (cons 'error '(herdr-error "Timed out waiting for herdr response"))
            (cons 'ok (gm/bagatelle-herdr-test-tab :labels '((eca.chat . "c1"))))))
      (funcall (car (gm/bagatelle-herdr-test-starts)))
      (dotimes (_ 4) (pump))
      (should (equal shown (list chat))))))

(ert-deftest gm/bagatelle-herdr-start-chat/other-harnesses-are-left-alone ()
  "A Claude start is not watched: nothing is shown, no timer is set."
  (gm/bagatelle-herdr-test-with-core (lambda (&rest _) (error "Asked herdr-core"))
    (herdr-agent-start-session "claude" nil :args '("x"))
    (should-not timers)
    (should-not requests)))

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
  "RET on text exits the minibuffer, and C-j does the same."
  (should (equal (gm/bagatelle-herdr-test-ret "hi") '(t . nil)))
  (should (eq (keymap-lookup gm/bagatelle-herdr--text-map "C-j")
              #'gm/bagatelle-herdr--exit-unless-blank))
  (should (eq (keymap-lookup gm/bagatelle-herdr--text-map "C-g") #'abort-minibuffers)))

;;; bagatelle--eca-herdr-beads-test.el ends here
