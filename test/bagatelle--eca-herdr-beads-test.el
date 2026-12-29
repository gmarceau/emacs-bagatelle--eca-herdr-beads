;;; bagatelle--eca-herdr-beads-test.el --- Tests for bagatelle--eca-herdr-beads  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; herdr.el's public functions are stubbed.  ECA is never
;; loaded: a fake stands in (see "a fake ECA").  `bd' is never run: the
;; tests fill the issue-prefix cache for a temporary directory.

;;; Code:

(require 'ert)
(require 'ert-x)
(require 'cl-lib)
(require 'compile)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads)
(require 'bagatelle--eca-herdr-beads-herdr)

;; No test shows a real notification: a turn end in any test (the
;; pseudocode tests end turns too) reaches this notifier at most.
(setq gm/bagatelle-notify-function #'ignore)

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
                  ((symbol-function 'gm/bagatelle-eca-herdr--chat-by-id)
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
                  ((symbol-function 'gm/bagatelle-eca-herdr--chat-by-id)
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
                  ((symbol-function 'gm/bagatelle-eca-herdr--chat-by-id) #'ignore))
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
                   ((symbol-function 'gm/bagatelle-eca-herdr--chat-by-id)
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

;;;; eca-pseudocode: a fake ECA

;; ECA itself is never loaded.  A session is a plist (:folders FOLDERS
;; :chats BUFFERS); the ECA functions the package calls are replaced
;; with `cl-letf'.  A turn ends when a test runs `eca-chat-finished-hook'
;; in a chat buffer, as ECA does.

(defvar eca--sessions nil)
(defvar eca-chat-finished-hook nil)
(defvar-local eca-chat--title nil)
(defvar-local eca-chat--custom-title nil)

(defvar-local gm/bagatelle-eca-pseudocode-test-draft ""
  "The fake chat's prompt content.")

(defvar gm/bagatelle-eca-pseudocode-test-sent nil
  "The prompts sent, newest first, as (SESSION CHAT-BUFFER PROMPT).")

(defvar gm/bagatelle-eca-pseudocode-test-answer "pseudo\n"
  "What the fake chat writes to the output file, or nil to write nothing.")

(defvar gm/bagatelle-eca-pseudocode-test-busy nil
  "Non-nil makes every fake chat busy.")

(defun gm/bagatelle-eca-pseudocode-test-chat (title)
  "Return a new fake chat buffer with TITLE (nil for none)."
  (let ((buffer (generate-new-buffer "<eca-chat:fake>")))
    (with-current-buffer buffer (setq eca-chat--title title))
    buffer))

(defun gm/bagatelle-eca-pseudocode-test-output (prompt)
  "Return the output file named in PROMPT."
  (and (string-match "pseudocode to \\([^ ]+\\) (it exists" prompt)
       (match-string 1 prompt)))

(defun gm/bagatelle-eca-pseudocode-test-input (prompt)
  "Return the input file named in PROMPT."
  (and (string-match "code in \\([^ ,]+?\\)[,.] " prompt)
       (match-string 1 prompt)))

(defun gm/bagatelle-eca-pseudocode-test-leftovers (root)
  "Return the request files left in ROOT."
  (directory-files root nil "\\`\\.pseudocode-"))

(defmacro gm/bagatelle-eca-pseudocode-test-with-fake-eca (&rest body)
  "Run BODY with a fake ECA.
Session `proj' has the workspace folder `proj-root' (a temporary
directory, also `default-directory') and the chats `chat-a' and
`chat-b', titled \"Author\" and \"Planner\".  Session `other' at
`other-root' has `chat-c', with no title.  A sent prompt writes
`gm/bagatelle-eca-pseudocode-test-answer' to the output file; the turn
ends only when the test ends it.  Afterwards, kill the chats and
delete the folders."
  (declare (indent 0))
  `(let* ((proj-root (make-temp-file "proj-" t))
          (other-root (make-temp-file "other-" t))
          (default-directory (file-name-as-directory proj-root))
          (chat-a (gm/bagatelle-eca-pseudocode-test-chat "Author"))
          (chat-b (gm/bagatelle-eca-pseudocode-test-chat "Planner"))
          (chat-c (gm/bagatelle-eca-pseudocode-test-chat nil))
          (proj (list :folders (list proj-root) :chats (list chat-a chat-b)))
          (other (list :folders (list other-root) :chats (list chat-c)))
          (eca--sessions (list (cons 1 proj) (cons 2 other)))
          (gm/bagatelle-eca-pseudocode-chat nil)
          (gm/bagatelle-eca-pseudocode-test-sent nil)
          (gm/bagatelle-eca-pseudocode-test-answer "pseudo\n")
          (gm/bagatelle-eca-pseudocode-test-busy nil)
          (new-chats nil))
     (ignore other new-chats)
     (unwind-protect
         (cl-letf (((symbol-function 'eca--session-workspace-folders)
                    (lambda (session) (plist-get session :folders)))
                   ((symbol-function 'eca-chat-buffers)
                    (lambda (session) (seq-filter #'buffer-live-p (plist-get session :chats))))
                   ((symbol-function 'eca-session)
                    (lambda ()
                      (seq-find (lambda (session) (memq (current-buffer) (plist-get session :chats)))
                                (mapcar #'cdr eca--sessions))))
                   ((symbol-function 'eca-chat-status)
                    (lambda (_buffer) (if gm/bagatelle-eca-pseudocode-test-busy 'running 'idle)))
                   ((symbol-function 'eca-chat--prompt-content)
                    (lambda () gm/bagatelle-eca-pseudocode-test-draft))
                   ((symbol-function 'eca-session-for-root)
                    (lambda (root)
                      (and (file-in-directory-p root proj-root) proj)))
                   ((symbol-function 'eca-chat--new-chat)
                    (lambda (session)
                      (let ((chat (gm/bagatelle-eca-pseudocode-test-chat nil)))
                        (push chat new-chats)
                        (plist-put session :chats (append (plist-get session :chats) (list chat))))))
                   ((symbol-function 'eca-chat--get-last-buffer)
                    (lambda (session) (car (last (plist-get session :chats)))))
                   ((symbol-function 'eca-chat--send-prompt)
                    (lambda (session prompt)
                      (push (list session (current-buffer) prompt)
                            gm/bagatelle-eca-pseudocode-test-sent)
                      (when gm/bagatelle-eca-pseudocode-test-answer
                        (with-temp-file (gm/bagatelle-eca-pseudocode-test-output prompt)
                          (insert gm/bagatelle-eca-pseudocode-test-answer))))))
           ,@body)
       (dolist (chat (append (list chat-a chat-b chat-c) new-chats))
         (when (buffer-live-p chat) (kill-buffer chat)))
       (delete-directory proj-root t)
       (delete-directory other-root t))))

(defun gm/bagatelle-eca-pseudocode-test-end-turn (chat)
  "End the turn of CHAT, as ECA does."
  (with-current-buffer chat (run-hooks 'eca-chat-finished-hook)))

(defun gm/bagatelle-eca-pseudocode-test-read-chat (input)
  "Call `gm/bagatelle-eca-pseudocode-read-chat', answering INPUT.
Return the result and the arguments of `completing-read'."
  (let (args)
    (cl-letf (((symbol-function 'completing-read)
               (lambda (&rest rest)
                 (setq args rest)
                 (if (equal input "") (or (nth 6 rest) "") input))))
      (list (gm/bagatelle-eca-pseudocode-read-chat) args))))

(defun gm/bagatelle-eca-pseudocode-test-run (chat)
  "Replace lines 2-3 of \"a\\nb\\nc\\nd\\n\" through CHAT.
Return the buffer, which the caller kills, and the request."
  (let ((buffer (generate-new-buffer "code")))
    (with-current-buffer buffer
      (insert "a\nb\nc\nd\n")
      (list buffer (gm/bagatelle-eca-pseudocode-replace-region 3 6 chat)))))

;;;; eca-pseudocode: choosing a chat

(ert-deftest gm/bagatelle-eca-pseudocode-chats/workspace-and-title-labels ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (should (equal (gm/bagatelle-eca-pseudocode-chats)
                   (list (cons (format "%s: Author" (file-name-nondirectory proj-root)) chat-a)
                         (cons (format "%s: Planner" (file-name-nondirectory proj-root)) chat-b)
                         (cons (format "%s: %s" (file-name-nondirectory other-root) (buffer-name chat-c))
                               chat-c))))))

(ert-deftest gm/bagatelle-eca-pseudocode-chats/same-title-gets-buffer-name ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (with-current-buffer chat-b (setq eca-chat--title "Author"))
    (should (string-suffix-p (format ": Author (%s)" (buffer-name chat-b))
                             (cadr (mapcar #'car (gm/bagatelle-eca-pseudocode-chats)))))))

(ert-deftest gm/bagatelle-eca-pseudocode-read-chat/returns-chat-and-remembers-it ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let ((label (car (rassq chat-b (gm/bagatelle-eca-pseudocode-chats)))))
      (should (eq (car (gm/bagatelle-eca-pseudocode-test-read-chat label)) chat-b))
      (should (eq gm/bagatelle-eca-pseudocode-chat chat-b)))))

(ert-deftest gm/bagatelle-eca-pseudocode-read-chat/default-is-the-last-choice ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let ((label (car (rassq chat-b (gm/bagatelle-eca-pseudocode-chats)))))
      (gm/bagatelle-eca-pseudocode-test-read-chat label)
      (let ((result (gm/bagatelle-eca-pseudocode-test-read-chat "")))
        (should (equal (nth 6 (cadr result)) label))
        (should (eq (car result) chat-b))))))

(ert-deftest gm/bagatelle-eca-pseudocode-read-chat/killed-default-is-dropped ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let ((label (car (rassq chat-a (gm/bagatelle-eca-pseudocode-chats)))))
      (setq gm/bagatelle-eca-pseudocode-chat chat-b)
      (kill-buffer chat-b)
      (should-not (nth 6 (cadr (gm/bagatelle-eca-pseudocode-test-read-chat label)))))))

(ert-deftest gm/bagatelle-eca-pseudocode-read-chat/title-finds-chat ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let* ((labels (mapcar #'car (gm/bagatelle-eca-pseudocode-chats)))
           (candidates (nth 1 (cadr (gm/bagatelle-eca-pseudocode-test-read-chat (car labels))))))
      (should (equal (car (completion-substring-all-completions "Planner" candidates nil 7))
                     (cadr labels))))))

(ert-deftest gm/bagatelle-eca-pseudocode-read-chat/no-chat-is-user-error ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let ((eca--sessions nil))
      (should-error (gm/bagatelle-eca-pseudocode-test-read-chat "x") :type 'user-error))))

(ert-deftest gm/bagatelle-eca-pseudocode-new-chat/new-chat-in-owning-session ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let* ((default-directory (file-name-as-directory (expand-file-name "src" proj-root)))
           (chat (gm/bagatelle-eca-pseudocode-new-chat)))
      (should (memq chat new-chats))
      (should (memq chat (plist-get proj :chats)))
      (should (eq gm/bagatelle-eca-pseudocode-chat chat)))))

(ert-deftest gm/bagatelle-eca-pseudocode-new-chat/no-session-names-the-folder ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (let* ((default-directory "/w/nowhere/")
           (err (should-error (gm/bagatelle-eca-pseudocode-new-chat) :type 'user-error)))
      (should (equal (cadr err) "No ECA session owns /w/nowhere/; start one there with M-x eca"))
      (should-not new-chats))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/prefix-argument-uses-a-new-chat ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (with-temp-buffer
      (let ((transient-mark-mode t))
        (insert "a\nb\n")
        (push-mark (point-min) t t)
        (cl-letf (((symbol-function 'completing-read)
                   (lambda (&rest _) (ert-fail "completing-read was called"))))
          (let ((current-prefix-arg '(4)))
            (call-interactively #'gm/bagatelle-eca-pseudocode-replace-region)))
        (should (eq (nth 1 (car gm/bagatelle-eca-pseudocode-test-sent)) (car new-chats)))
        (gm/bagatelle-eca-pseudocode-test-end-turn (car new-chats))
        (should (equal (buffer-string) "pseudo\n"))))))

;;;; eca-pseudocode: the request

(ert-deftest gm/bagatelle-eca-pseudocode--make-request/expands-to-full-lines ()
  (with-temp-buffer
    (insert "one\ntwo\nthree\n")
    (let ((request (gm/bagatelle-eca-pseudocode--make-request 6 10 nil)))
      (should (= (gm/bagatelle-eca-pseudocode--request-start request) 5))
      (should (= (gm/bagatelle-eca-pseudocode--request-stop request) 15))
      (should (equal (gm/bagatelle-eca-pseudocode--request-newline request) "\n")))))

(ert-deftest gm/bagatelle-eca-pseudocode--make-request/line-numbers-ignore-narrowing ()
  (with-temp-buffer
    (insert "1\n2\n3\n4\n5\n")
    (narrow-to-region 5 (point-max))
    (let ((request (gm/bagatelle-eca-pseudocode--make-request 7 9 nil)))
      (should (= (gm/bagatelle-eca-pseudocode--request-first-line request) 4))
      (should (= (gm/bagatelle-eca-pseudocode--request-last-line request) 4)))))

(ert-deftest gm/bagatelle-eca-pseudocode--make-request/last-line-without-newline ()
  (with-temp-buffer
    (insert "a\nb")
    (should (equal (gm/bagatelle-eca-pseudocode--request-newline
                    (gm/bagatelle-eca-pseudocode--make-request 3 4 nil))
                   ""))))

(ert-deftest gm/bagatelle-eca-pseudocode--prompt/names-files-and-lines ()
  (with-temp-buffer
    (insert "a\nb\n")
    (setq buffer-file-name "/tmp/x.el")
    (let ((gm/bagatelle-eca-pseudocode-instructions "Do it.")
          (request (gm/bagatelle-eca-pseudocode--make-request 3 5 nil)))
      (setf (gm/bagatelle-eca-pseudocode--request-input request) "/tmp/in.el"
            (gm/bagatelle-eca-pseudocode--request-output request) "/tmp/out.txt")
      (should (equal (gm/bagatelle-eca-pseudocode--prompt request)
                     "Read the code in /tmp/in.el, lines 2-2 of /tmp/x.el. Do it. Write only the pseudocode to /tmp/out.txt (it exists and is empty: overwrite it), and change no other file.")))
    (set-buffer-modified-p nil)
    (setq buffer-file-name nil)))

(ert-deftest gm/bagatelle-eca-pseudocode--prompt/no-file-name-for-non-file-buffer ()
  (with-temp-buffer
    (insert "a\n")
    (let ((request (gm/bagatelle-eca-pseudocode--make-request 1 2 nil)))
      (setf (gm/bagatelle-eca-pseudocode--request-input request) "/tmp/in.txt"
            (gm/bagatelle-eca-pseudocode--request-output request) "/tmp/out.txt")
      (should (string-prefix-p "Read the code in /tmp/in.txt. Rewrite it as pseudocode"
                               (gm/bagatelle-eca-pseudocode--prompt request))))))

;;;; eca-pseudocode: replace-region

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/replaces-full-lines-when-turn-ends ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (progn
            (should (equal (butlast (car gm/bagatelle-eca-pseudocode-test-sent))
                           (list proj chat-a)))
            (should (equal (with-current-buffer buffer (buffer-string)) "a\nb\nc\nd\n"))
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should (equal (with-current-buffer buffer (buffer-string)) "a\npseudo\nd\n")))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/files-in-chat-workspace-root ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (with-temp-buffer
      (insert "a\n")
      (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-c)
      (let ((prompt (nth 2 (car gm/bagatelle-eca-pseudocode-test-sent))))
        (should (equal (file-name-directory (gm/bagatelle-eca-pseudocode-test-input prompt))
                       (file-name-as-directory other-root)))
        (should (equal (file-name-directory (gm/bagatelle-eca-pseudocode-test-output prompt))
                       (file-name-as-directory other-root))))
      (gm/bagatelle-eca-pseudocode-test-end-turn chat-c))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/read-only-during-turn ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (with-current-buffer buffer
            (should buffer-read-only)
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should-not buffer-read-only))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/second-run-is-refused ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (with-current-buffer buffer
            (should-error (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-b)
                          :type 'buffer-read-only)
            (should (= (length gm/bagatelle-eca-pseudocode-test-sent) 1))
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/other-chat-turn-end-is-ignored ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (with-current-buffer buffer
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-b)
            (run-hooks 'eca-chat-finished-hook)
            (should buffer-read-only)
            (should (equal (buffer-string) "a\nb\nc\nd\n"))
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should (equal (buffer-string) "a\npseudo\nd\n")))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/second-turn-end-does-nothing ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (with-current-buffer buffer
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should-not (local-variable-p 'eca-chat-finished-hook chat-a))
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should (equal (buffer-string) "a\npseudo\nd\n")))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/replacement-is-one-undo-step ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (with-current-buffer buffer
            (buffer-enable-undo)
            (undo-boundary)
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (undo-boundary)
            (primitive-undo 1 (cdr buffer-undo-list))
            (setq buffer-undo-list (cdr buffer-undo-list))
            (should (equal (buffer-string) "a\nb\nc\nd\n")))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/deletes-files-on-success ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (progn
            (should (= (length (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)) 2))
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/empty-output-keeps-lines-deletes-files ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (setq gm/bagatelle-eca-pseudocode-test-answer nil)
    (pcase-let ((`(,buffer ,_) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (ert-with-message-capture messages
            (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
            (should (equal (with-current-buffer buffer (buffer-string)) "a\nb\nc\nd\n"))
            (should-not (buffer-local-value 'buffer-read-only buffer))
            (should (string-match-p "No pseudocode .*(the chat wrote nothing)" messages))
            (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/unused-text-is-kept-and-named ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (pcase-let ((`(,buffer ,request) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (ert-with-message-capture messages
        (kill-buffer buffer)
        (gm/bagatelle-eca-pseudocode-test-end-turn chat-a)
        (let ((output (gm/bagatelle-eca-pseudocode--request-output request)))
          (should (string-match-p (concat "not used (the buffer was killed); it is in "
                                          (regexp-quote output))
                                  messages))
          (should (equal (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)
                         (list (file-name-nondirectory output)))))))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/timeout-gives-up ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (setq gm/bagatelle-eca-pseudocode-test-answer nil)
    (let ((gm/bagatelle-eca-pseudocode-timeout 0.01))
      (pcase-let ((`(,buffer ,request) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
        (unwind-protect
            (ert-with-message-capture messages
              (with-timeout (5 (ert-fail "no timeout"))
                (while (not (gm/bagatelle-eca-pseudocode--request-done request))
                  (accept-process-output nil 0.02)))
              (should (string-match-p "No pseudocode .*(timed out)" messages))
              (should-not (buffer-local-value 'buffer-read-only buffer))
              (should (equal (with-current-buffer buffer (buffer-string)) "a\nb\nc\nd\n"))
              (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)))
          (kill-buffer buffer))))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/killed-chat-gives-up ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (setq gm/bagatelle-eca-pseudocode-test-answer nil)
    (pcase-let ((`(,buffer ,request) (gm/bagatelle-eca-pseudocode-test-run chat-a)))
      (unwind-protect
          (ert-with-message-capture messages
            (kill-buffer chat-a)
            (should (gm/bagatelle-eca-pseudocode--request-done request))
            (should (string-match-p "the chat was closed" messages))
            (should-not (buffer-local-value 'buffer-read-only buffer))
            (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)))
        (kill-buffer buffer)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/busy-chat-is-refused ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (setq gm/bagatelle-eca-pseudocode-test-busy t)
    (with-temp-buffer
      (insert "a\n")
      (should-error (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-a)
                    :type 'user-error)
      (should-not buffer-read-only)
      (should-not gm/bagatelle-eca-pseudocode-test-sent))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/chat-with-draft-is-refused ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (with-current-buffer chat-a (setq gm/bagatelle-eca-pseudocode-test-draft "half a thought"))
    (with-temp-buffer
      (insert "a\n")
      (let ((err (should-error (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-a)
                               :type 'user-error)))
        (should (string-match-p "has a draft" (cadr err))))
      (should-not buffer-read-only)
      (should-not gm/bagatelle-eca-pseudocode-test-sent)
      (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root)))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/read-only-buffer-is-refused ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (with-temp-buffer
      (insert "a\n")
      (setq buffer-read-only t)
      (should-error (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-a)
                    :type 'buffer-read-only))))

(ert-deftest gm/bagatelle-eca-pseudocode-replace-region/send-failure-cleans-up ()
  (gm/bagatelle-eca-pseudocode-test-with-fake-eca
    (cl-letf (((symbol-function 'eca-chat--send-prompt)
               (lambda (&rest _) (user-error "This chat is closed"))))
      (with-temp-buffer
        (insert "a\n")
        (should-error (gm/bagatelle-eca-pseudocode-replace-region 1 2 chat-a)
                      :type 'user-error)
        (should-not buffer-read-only)
        (should-not (local-variable-p 'eca-chat-finished-hook chat-a))
        (should-not (gm/bagatelle-eca-pseudocode-test-leftovers proj-root))))))

;;;; beads

(defmacro gm/bagatelle-beads-test-in-project (prefix &rest body)
  "Run BODY in a temporary beads project whose issue prefix is PREFIX.
The prefix is put in the cache, so `bd' is never run."
  (declare (indent 1))
  `(let* ((root (file-name-as-directory (make-temp-file "beads-proj-" t)))
          (default-directory root)
          (gm/bagatelle-beads--prefix-cache (make-hash-table :test #'equal)))
     (unwind-protect
         (progn
           (make-directory (expand-file-name ".beads" root))
           (write-region "{}" nil (expand-file-name ".beads/metadata.json" root) nil 'silent)
           (puthash root ,prefix gm/bagatelle-beads--prefix-cache)
           ,@body)
       (delete-directory root t))))

(defun gm/bagatelle-beads-test-id-at (text)
  "Return the bead id in TEXT at its \"|\", or nil."
  (with-temp-buffer
    (insert text)
    (goto-char (point-min))
    (search-forward "|")
    (delete-char -1)
    (thing-at-point 'gm/bagatelle-beads-id t)))

(ert-deftest gm/bagatelle-beads-id/at-point ()
  (gm/bagatelle-beads-test-in-project "proj"
    (should (equal (gm/bagatelle-beads-test-id-at "see proj-ee|5.10 now") "proj-ee5.10"))
    (should (equal (gm/bagatelle-beads-test-id-at "(proj-|5st)") "proj-5st"))
    (should (equal (gm/bagatelle-beads-test-id-at "end: proj-12|.") "proj-12"))))

(ert-deftest gm/bagatelle-beads-id/not-in-words-or-paths ()
  (gm/bagatelle-beads-test-in-project "proj"
    (should-not (gm/bagatelle-beads-test-id-at "myproj-ab|c"))
    (should-not (gm/bagatelle-beads-test-id-at "src/proj-ab|c/x"))
    (should-not (gm/bagatelle-beads-test-id-at "other-ab|c"))))

(ert-deftest gm/bagatelle-beads-id/none-outside-a-beads-project ()
  (let ((default-directory (file-name-as-directory (make-temp-file "no-beads-" t))))
    (unwind-protect
        (should-not (gm/bagatelle-beads-test-id-at "proj-ab|c"))
      (delete-directory default-directory t))))

(ert-deftest gm/bagatelle-beads-id/no-prefix-means-no-ids ()
  (gm/bagatelle-beads-test-in-project nil
    (should-not (gm/bagatelle-beads-id-regexp))))

(ert-deftest gm/bagatelle-beads--read-id/annotates-candidates ()
  (cl-letf (((symbol-function 'gm/bagatelle-beads-list-candidates)
             (lambda () '(("proj-abc" . "P2 Fix it") ("proj-def" . "P1 Other"))))
            ((symbol-function 'completing-read)
             (lambda (_prompt table &rest _)
               (let ((annotate (alist-get 'annotation-function
                                          (cdr (funcall table "" nil 'metadata)))))
                 (list (all-completions "proj-a" table)
                       (funcall annotate "proj-def"))))))
    (should (equal (gm/bagatelle-beads--read-id "Bead: ")
                   '(("proj-abc") "P1 Other")))))

(ert-deftest gm/bagatelle-beads--read-id/falls-back-to-read-string ()
  (cl-letf (((symbol-function 'gm/bagatelle-beads-list-candidates) #'ignore)
            ((symbol-function 'read-string) (lambda (&rest _) "typed")))
    (should (equal (gm/bagatelle-beads--read-id "Bead: ") "typed"))))

(ert-deftest gm/bagatelle-beads--buttonize-ids/makes-buttons ()
  (gm/bagatelle-beads-test-in-project "proj"
    (with-temp-buffer
      (insert "○ proj-abc.1 · Title  see src/proj-def\n")
      (let ((compilation-filter-start (point-min)))
        (gm/bagatelle-beads--buttonize-ids))
      (goto-char (point-min))
      (let ((button (next-button (point))))
        (should (equal (button-label button) "proj-abc.1"))
        (should (eq (button-type button) 'gm/bagatelle-beads-id-button))
        (should-not (next-button (button-end button)))))))

(ert-deftest gm/bagatelle-beads--show-long-lines/only-in-bd-buffers ()
  (with-temp-buffer
    (setq-local compilation-max-output-line-length 400)
    (setq-local compilation-arguments '("make all"))
    (gm/bagatelle-beads--show-long-lines nil)
    (should (eql compilation-max-output-line-length 400))
    (setq-local compilation-arguments '("CLICOLOR_FORCE=1 bd list --limit 0 </dev/null"))
    (gm/bagatelle-beads--show-long-lines nil)
    (should-not compilation-max-output-line-length)))

;;;; er

(defun gm/bagatelle-er-test-skip (text mode)
  "Run the backtick skip in MODE on TEXT at its \"|\"; return point's column."
  (with-temp-buffer
    (funcall mode)
    (insert text)
    (goto-char (point-min))
    (search-forward "|")
    (delete-char -1)
    (gm/bagatelle-er--skip-opening-backtick)
    (current-column)))

(ert-deftest gm/bagatelle-er--skip-opening-backtick/steps-onto-the-name ()
  (should (= (gm/bagatelle-er-test-skip "use |`eca` here" #'text-mode) 5)))

(ert-deftest gm/bagatelle-er--skip-opening-backtick/not-before-space-or-in-lisp ()
  (should (= (gm/bagatelle-er-test-skip "a |` b" #'text-mode) 2))
  (should (= (gm/bagatelle-er-test-skip ";; |`foo'" #'emacs-lisp-mode) 3)))

(ert-deftest gm/bagatelle-er--keep-point/disables-point-adjustment ()
  (let ((disable-point-adjustment nil))
    (gm/bagatelle-er--keep-point)
    (should disable-point-adjustment)))

;;;; Keys

(ert-deftest gm/bagatelle-beads-test-keys/bound-at-load ()
  (should (eq (keymap-global-lookup "C-c f b") #'gm/bagatelle-beads-show-bead-at-point))
  (should (eq (keymap-global-lookup "C-c f B") #'gm/bagatelle-beads-show-bead))
  (should (eq (keymap-global-lookup "C-c e h") #'gm/bagatelle-herdr-send))
  (should (eq (keymap-global-lookup "M-=") #'er/expand-region))
  (should (eq (keymap-global-lookup "M-+") #'er/contract-region)))

(defmacro gm/bagatelle-beads-test--with-global-map (&rest body)
  "Run BODY with an empty global map, and restore the real one after."
  (declare (indent 0))
  `(let ((saved (current-global-map)))
     (unwind-protect
         (progn (use-global-map (make-sparse-keymap)) ,@body)
       (use-global-map saved))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/unbound-becomes-prefix ()
  (gm/bagatelle-beads-test--with-global-map
    (gm/bagatelle-beads--ensure-prefix "C-c f")
    (should (keymapp (keymap-global-lookup "C-c f")))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/prefix-is-left-alone ()
  (gm/bagatelle-beads-test--with-global-map
    (keymap-global-set "C-c f x" #'ignore)
    (gm/bagatelle-beads--ensure-prefix "C-c f")
    (should (eq (keymap-global-lookup "C-c f x") #'ignore))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/command-is-an-error ()
  (gm/bagatelle-beads-test--with-global-map
    (keymap-global-set "C-c f" #'ignore)
    (let ((err (should-error (gm/bagatelle-beads--ensure-prefix "C-c f"))))
      (should (string-match-p "C-c f is bound to .ignore." (cadr err))))
    (should (eq (keymap-global-lookup "C-c f") #'ignore))))

;;;; notify (bagatelle--eca-herdr-beads-notify.el)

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
APPROVAL is ECA's `:manualApproval'; CWD is the chat buffer's directory."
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

;;; bagatelle--eca-herdr-beads-test.el ends here
