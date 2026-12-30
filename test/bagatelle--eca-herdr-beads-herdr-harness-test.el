;;; bagatelle--eca-herdr-beads-herdr-harness-test.el --- Tests for bagatelle--eca-herdr-beads-herdr-harness  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; The tests of bagatelle--eca-herdr-beads-herdr-harness.el: the
;; goatbetween as a herdr.el harness, and showing the ECA chat of one
;; started, resumed or visited from herdr.el.  herdr-core is made up and
;; ECA is never loaded.

;;; Code:

(require 'ert)
(require 'cl-lib)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'seq)
(require 'herdr-agent)
(require 'bagatelle--eca-herdr-beads-herdr-harness)

(ert-deftest gm/bagatelle-herdr-harness/registered ()
  "The goatbetween is a herdr.el harness that starts and resumes ECA chats."
  (let ((harness (cdr (assoc "eca-herdr-goatbetween" herdr-agent-harnesses))))
    (should (equal (plist-get harness :label) "ECA"))
    (should (equal (plist-get harness :arguments) '((start "--new") (resume :reference))))
    (should (eq (plist-get harness :sessions) #'gm/bagatelle-herdr-harness-resumable-chats)))
  (should (equal (cdr (assoc "eca" herdr-agent-app-kinds)) "eca-herdr-goatbetween")))

(ert-deftest gm/bagatelle-herdr-harness/started-without-waiting ()
  "A goatbetween starts from herdr.el with :wait nil and :attach nil.
Other harnesses start as asked.  The goatbetween reports nothing until
this Emacs gave it its chat, so herdr.el must not hold Emacs until the
first report; and the chat is already an Emacs buffer, so no terminal
shows the herdr tab."
  (let (calls)
    ;; Innermost (depth 100), so this package's advice runs around it.
    (advice-add 'herdr-agent-start-session :override
                (lambda (kind _name &rest args) (push (list kind args) calls))
                '((name . gm/bagatelle-herdr-harness-test-record) (depth . 100)))
    (unwind-protect
        (progn
          (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("--new"))
          (herdr-agent-start-session "claude" nil :args '("x") :wait t :attach t))
      (advice-remove 'herdr-agent-start-session 'gm/bagatelle-herdr-harness-test-record))
    (should (equal (reverse calls)
                   '(("eca-herdr-goatbetween" (:args ("--new") :wait nil :attach nil))
                     ("claude" (:args ("x") :wait t :attach t)))))))

(defun gm/bagatelle-herdr-harness-test-chat-entry (&optional chat-id)
  "Return the entry of a goatbetween labelled eca.chat=CHAT-ID.
With CHAT-ID nil, the herdr tab has no eca.chat label."
  `((terminal_id . "t6") (server_key . "/s.sock") (agent . "eca-herdr-goatbetween")
    (name . "chat")
    (tokens . ,(and chat-id `((eca.chat . ,chat-id))))))

(ert-deftest gm/bagatelle-herdr-harness-show-chat/hooked-before-herdr-agent ()
  "This package is the first herdr.el asks how to show an entry.
`herdr-agent-attach-entry' would otherwise claim a goatbetween
and attach it as a terminal."
  (let ((hook (default-value 'herdr-attach-functions)))
    (should (memq #'gm/bagatelle-herdr-harness--show-chat hook))
    (should (< (seq-position hook #'gm/bagatelle-herdr-harness--show-chat)
               (seq-position hook #'herdr-agent-attach-entry)))))

(ert-deftest gm/bagatelle-herdr-harness-show-chat/shows-the-chat-by-id ()
  "An ECA entry shows the chat buffer its eca.chat label names."
  (let ((chat (generate-new-buffer " *chat c1*"))
        asked)
    (unwind-protect
        (cl-letf (((default-value 'features) (cons 'eca-chat features))
                  ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id)
                   (lambda (id) (push id asked) (and (equal id "c1") chat))))
          (save-window-excursion
            (should (eq (gm/bagatelle-herdr-harness--show-chat
                         (gm/bagatelle-herdr-harness-test-chat-entry "c1"))
                        chat))
            (should (eq (window-buffer (selected-window)) chat)))
          (should (equal asked '("c1"))))
      (kill-buffer chat))))

(ert-deftest gm/bagatelle-herdr-harness-show-chat/keeps-herdr-display-action ()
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
              (should (eq (gm/bagatelle-herdr-harness--show-chat
                           (gm/bagatelle-herdr-harness-test-chat-entry "c1"))
                          chat)))
            (should-not (get-buffer-window chat t))))
      (kill-buffer chat))))

(ert-deftest gm/bagatelle-herdr-harness-show-chat/no-label-or-buffer-is-user-error ()
  "With no eca.chat label, or no open chat of that id, nothing is shown.
Nor with ECA not loaded.  No terminal is attached instead: the error
says why."
  (cl-letf (((default-value 'features) (cons 'eca-chat features))
                  ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id) #'ignore))
    (should (string-match-p
             "no eca\\.chat label"
             (cadr (should-error (gm/bagatelle-herdr-harness--show-chat
                                  (gm/bagatelle-herdr-harness-test-chat-entry))
                                 :type 'user-error))))
    (should (string-match-p
             "c9.*no open buffer"
             (cadr (should-error (gm/bagatelle-herdr-harness--show-chat
                                  (gm/bagatelle-herdr-harness-test-chat-entry "c9"))
                                 :type 'user-error)))))
  (cl-letf (((default-value 'features) (remq 'eca-chat features)))
    (should-error (gm/bagatelle-herdr-harness--show-chat (gm/bagatelle-herdr-harness-test-chat-entry "c1"))
                  :type 'user-error)))

(ert-deftest gm/bagatelle-herdr-harness-show-chat/other-harnesses-are-left-alone ()
  "Any other entry is left to herdr.el."
  (should-not (gm/bagatelle-herdr-harness--show-chat
               '((terminal_id . "t1") (agent . "claude")
                 (tokens . ((eca.chat . "c1")))))))

;;;; Going to a chat started or resumed from herdr.el

(defmacro gm/bagatelle-herdr-harness-test-with-core (answer &rest body)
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
                       '((name . gm/bagatelle-herdr-harness-test-start) (depth . 100)))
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
             (advice-remove 'herdr-agent-start-session 'gm/bagatelle-herdr-harness-test-start)))
       (kill-buffer chat))))

(defun gm/bagatelle-herdr-harness-test-tab (&rest fields)
  "Return the `terminal.get' answer of herdr tab t9 with FIELDS.
FIELDS is a plist: :labels (an alist) and :state (default \"live\")."
  `((address . "t9") (argv . ("eca-herdr-goatbetween" "--new"))
    (state . ,(or (plist-get fields :state) "live"))
    (labels . ,(plist-get fields :labels))))

(defun gm/bagatelle-herdr-harness-test-starts ()
  "Return the ways herdr.el starts and resumes an ECA chat, as functions."
  (list (lambda () (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("--new")))
        (lambda () (herdr-agent-start-session "eca-herdr-goatbetween" nil :args '("c1")))))

(ert-deftest gm/bagatelle-herdr-harness-start-chat/shows-the-chat-without-holding-emacs ()
  "Starting or resuming an ECA chat shows its buffer once the herdr tab has it.
The start returns at once: herdr-core is asked nothing until a timer
runs, and each look waits for no answer.  A herdr tab not labelled yet
is looked at again."
  (dolist (start (gm/bagatelle-herdr-harness-test-starts))
    (let ((looks 0))
      (gm/bagatelle-herdr-harness-test-with-core
          (lambda (method params)
            (should (equal method "terminal.get"))
            (should (equal params '((terminal . "t9"))))
            (cl-incf looks)
            (cons 'ok (if (< looks 2)
                          (gm/bagatelle-herdr-harness-test-tab)
                        (gm/bagatelle-herdr-harness-test-tab :labels '((eca.chat . "c1"))))))
        (funcall start)
        (should (= (length timers) 1))
        (should-not requests)
        (should-not shown)
        (dotimes (_ 4) (pump))
        (should (= looks 2))
        (should (equal shown (list chat)))
        (should-not timers)
        (should-not messages)))))

(ert-deftest gm/bagatelle-herdr-harness-start-chat/a-refusal-says-why ()
  "A goatbetween that ends before it has a chat shows what it printed.
As when a resumed chat has a herdr tab already, or no ECA session holds
the folder of a new chat.  No chat is shown."
  (dolist (why '("eca-herdr-goatbetween: this chat already has herdr tab t1p0"
                 "eca-herdr-goatbetween: could not create a new chat: No ECA session holds /w/"))
    (dolist (start (gm/bagatelle-herdr-harness-test-starts))
      (gm/bagatelle-herdr-harness-test-with-core
          (lambda (method _params)
            (pcase method
              ("terminal.get" (cons 'ok (gm/bagatelle-herdr-harness-test-tab :state "finished")))
              ("terminal.read" (cons 'ok `((text . ,(concat "\e]2;ECA\a\n" why "\n\n\n")))))))
        (funcall start)
        (dotimes (_ 3) (pump))
        (should-not shown)
        (should (equal messages (list why)))
        (should-not timers)
        (should-not requests)))))

(ert-deftest gm/bagatelle-herdr-harness-start-chat/a-silent-end-or-no-chat-in-time ()
  "A herdr tab that ends silently, or gets no chat in time, is said so.
That is, one that ends saying nothing, or still has no chat after
`gm/bagatelle-herdr-harness-chat-start-seconds'."
  (gm/bagatelle-herdr-harness-test-with-core
      (lambda (method _params)
        (pcase method
          ("terminal.get" (cons 'ok (gm/bagatelle-herdr-harness-test-tab :state "finished")))
          ("terminal.read" (cons 'error '(herdr-error "Gone")))))
    (funcall (car (gm/bagatelle-herdr-harness-test-starts)))
    (dotimes (_ 3) (pump))
    (should (string-match-p "t9 ended before it had an ECA chat" (car messages))))
  (let ((gm/bagatelle-herdr-harness-chat-start-seconds 0))
    (gm/bagatelle-herdr-harness-test-with-core
        (lambda (_method _params) (cons 'ok (gm/bagatelle-herdr-harness-test-tab)))
      (funcall (car (gm/bagatelle-herdr-harness-test-starts)))
      (dotimes (_ 3) (pump))
      (should-not shown)
      (should-not timers)
      (should (string-match-p "t9 has no ECA chat after 0s" (car messages))))))

(ert-deftest gm/bagatelle-herdr-harness-start-chat/a-failed-look-looks-again ()
  "When herdr-core does not answer a look, the next timer looks again."
  (let ((looks 0))
    (gm/bagatelle-herdr-harness-test-with-core
        (lambda (_method _params)
          (if (< (cl-incf looks) 2)
              (cons 'error '(herdr-error "Timed out waiting for herdr response"))
            (cons 'ok (gm/bagatelle-herdr-harness-test-tab :labels '((eca.chat . "c1"))))))
      (funcall (car (gm/bagatelle-herdr-harness-test-starts)))
      (dotimes (_ 4) (pump))
      (should (equal shown (list chat))))))

(ert-deftest gm/bagatelle-herdr-harness-start-chat/other-harnesses-are-left-alone ()
  "A Claude start is not watched: nothing is shown, no timer is set."
  (gm/bagatelle-herdr-harness-test-with-core (lambda (&rest _) (error "Asked herdr-core"))
    (herdr-agent-start-session "claude" nil :args '("x"))
    (should-not timers)
    (should-not requests)))

(provide 'bagatelle--eca-herdr-beads-herdr-harness-test)
;;; bagatelle--eca-herdr-beads-herdr-harness-test.el ends here
