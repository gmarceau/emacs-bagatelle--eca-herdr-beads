;;; bagatelle--eca-herdr-beads-herdr-live-test.el --- Live tests against a throwaway hc core  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; These tests run this package and herdr.el against a real herdr core:
;; a throwaway one, started on a temporary socket with its own HOME,
;; never the core you use every day.  The Claude agents in it are
;; test/fake-claude, run under the name `claude' (herdr takes a terminal
;; for a Claude agent by its program's file name).  The fake draws an
;; input line like Claude Code's and stashes its draft on C-s, so the
;; draft keeping of `herdr-agent-prompt' can be tested too.
;;
;; They are tagged `live' and are skipped unless BAGATELLE_LIVE=1.  Run
;; them with `task integration-test'; `task test' leaves them out.  They need
;; `hc' on PATH (or $HC) and python3.  They warn when hc is not the
;; version the fixtures were recorded with (test/fixtures/hc-version).
;; Each wait for text on a screen gives up after
;; `gm/bagatelle-live-wait-seconds', and the whole run after
;; `gm/bagatelle-live-budget-seconds'.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'seq)
(require 'subr-x)
(require 'herdr)
(require 'herdr-agent)
(require 'bagatelle--eca-herdr-beads-herdr-send)
(require 'bagatelle--eca-herdr-beads-herdr-harness)

(defconst gm/bagatelle-live-test-dir
  (file-name-directory (or load-file-name buffer-file-name))
  "The directory of this file.")

(defvar gm/bagatelle-live-wait-seconds 5
  "Seconds to wait for text to appear on a screen before failing.")

(defvar gm/bagatelle-live-budget-seconds 60
  "Seconds the whole live run may take before Emacs is stopped.")

(defvar gm/bagatelle-live-hc (or (getenv "HC") "hc")
  "The hc executable the live tests run.")

(defvar gm/bagatelle-live--watchdog nil
  "The timer that stops a live run going over its budget.")

(defvar gm/bagatelle-live--checked-version nil
  "Non-nil once hc's version was compared with the fixtures'.")

(defun gm/bagatelle-live--skip-unless-enabled ()
  "Skip the current test unless BAGATELLE_LIVE is 1."
  (unless (equal (getenv "BAGATELLE_LIVE") "1")
    (ert-skip "Live tests run only with BAGATELLE_LIVE=1 (task integration-test)")))

(defun gm/bagatelle-live--hc (&rest args)
  "Run hc with ARGS and return its output; signal an error when it fails."
  (with-temp-buffer
    (let ((status (apply #'call-process gm/bagatelle-live-hc nil t nil args)))
      (unless (eql status 0)
        (error "Running hc %s failed (%s): %s" (string-join args " ") status (buffer-string)))
      (buffer-string))))

(defun gm/bagatelle-live--check-version ()
  "Warn once when hc is not the version the fixtures were recorded with."
  (unless gm/bagatelle-live--checked-version
    (setq gm/bagatelle-live--checked-version t)
    (let ((recorded (with-temp-buffer
                      (insert-file-contents
                       (expand-file-name "fixtures/hc-version" gm/bagatelle-live-test-dir))
                      (string-trim (buffer-string))))
          (running (string-trim (gm/bagatelle-live--hc "--version"))))
      (unless (equal recorded running)
        (message "WARNING: running %s, but the fixtures were recorded with %s"
                 running recorded)))))

(defun gm/bagatelle-live--start-watchdog ()
  "Stop Emacs when the live run goes over `gm/bagatelle-live-budget-seconds'.
`kill-emacs-hook' still runs, which stops the cores still running."
  (unless gm/bagatelle-live--watchdog
    (setq gm/bagatelle-live--watchdog
          (run-at-time gm/bagatelle-live-budget-seconds nil
                       (lambda ()
                         (message "Live tests took over %ss: stopping"
                                  gm/bagatelle-live-budget-seconds)
                         (kill-emacs 2))))))

(defun gm/bagatelle-live--stop-core (directory socket processes)
  "Stop the core on SOCKET and delete DIRECTORY and SOCKET.
Delete the processes started since PROCESSES were the live ones too."
  (dolist (process (process-list))
    (unless (memq process processes)
      (delete-process process)))
  (ignore-errors (gm/bagatelle-live--hc "server" "stop"))
  (delete-directory directory t)
  (when (file-exists-p socket) (delete-file socket)))

(defmacro gm/bagatelle-live-with-core (&rest body)
  "Run BODY against a throwaway hc core, then stop it and delete it all.
The core has its own HOME and state under a temporary directory and its
socket under /tmp (macOS caps a socket path at 104 bytes).  In BODY,
`herdr-socket-path' and HC_SOCKET point at it, hc runs with that HOME,
and the variable `bin' names a directory holding `claude', the fake."
  (declare (indent 0) (debug t))
  `(progn
     (gm/bagatelle-live--skip-unless-enabled)
     (gm/bagatelle-live--start-watchdog)
     (gm/bagatelle-live--check-version)
     (let* ((directory (file-truename (make-temp-file "bagatelle-live-" t)))
            (socket (concat (make-temp-name "/tmp/hcl-") ".sock"))
            (bin (expand-file-name "bin" directory))
            (processes (process-list))
            (process-environment
             (append (list (concat "HOME=" (expand-file-name "home" directory))
                           (concat "XDG_STATE_HOME=" (expand-file-name "state" directory))
                           (concat "HC_SOCKET=" socket))
                     process-environment))
            (default-directory (file-name-as-directory
                                (expand-file-name "home/proj" directory)))
            (herdr-socket-path socket)
            (herdr-auto-start-server nil)
            (stop (lambda () (gm/bagatelle-live--stop-core directory socket processes))))
       (ignore bin)
       (make-directory default-directory t)
       (make-directory bin)
       (make-symbolic-link (expand-file-name "fake-claude" gm/bagatelle-live-test-dir)
                           (expand-file-name "claude" bin))
       (add-hook 'kill-emacs-hook stop)
       (unwind-protect
           (progn
             (gm/bagatelle-live--hc "server" "start")
             ,@body)
         (remove-hook 'kill-emacs-hook stop)
         (funcall stop)))))

(defun gm/bagatelle-live-run (bin name &optional program)
  "Start PROGRAM (default the fake claude in BIN) as the terminal NAME.
Wait until it is ready for input, and return its address."
  (let ((answer (json-parse-string
                 (gm/bagatelle-live--hc "run" "--bg" "--name" name
                                        (or program (expand-file-name "claude" bin)))
                 :object-type 'alist)))
    ;; Not `hc wait --output ready': it only sees output printed after it
    ;; starts, so a fake already showing its banner makes it time out.
    (unless program
      (gm/bagatelle-live-wait-for (cons (herdr-server-key) (alist-get 'address answer))
                                  "claude ready"))
    (alist-get 'address answer)))

(defun gm/bagatelle-live-entry (name)
  "Return the entry of the agent NAME."
  (or (seq-find (lambda (entry) (equal (alist-get 'name entry) name))
                (gm/bagatelle-herdr-agents))
      (error "No agent named %s" name)))

(defun gm/bagatelle-live-target (entry)
  "Return the (SERVER-KEY . TERMINAL) target of ENTRY."
  (cons (alist-get 'server_key entry) (alist-get 'terminal_id entry)))

(defun gm/bagatelle-live-wait-for (target regexp)
  "Wait until TARGET's screen matches REGEXP and return the screen.
Fail the test with the last screen after `gm/bagatelle-live-wait-seconds'."
  (let ((deadline (+ (float-time) gm/bagatelle-live-wait-seconds))
        screen)
    (while (and (not (string-match-p regexp (setq screen (or (herdr-agent-read target) ""))))
                (< (float-time) deadline))
      (sleep-for 0.1))
    (unless (string-match-p regexp screen)
      (ert-fail (list "Screen never matched" regexp screen)))
    screen))

(ert-deftest gm/bagatelle-live/lists-the-fake-claude ()
  "The fake Claude is listed; a plain shell is not."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (gm/bagatelle-live-run bin "shell" "/bin/sh")
    (let ((claude (gm/bagatelle-herdr-agents)))
      (should (equal (mapcar (lambda (entry) (alist-get 'name entry)) claude)
                     '("author")))
      (should (equal (alist-get 'agent (car claude)) "claude"))
      (should (alist-get 'server_key (car claude))))))

(ert-deftest gm/bagatelle-live/picker-returns-the-chosen-agent ()
  "The picker offers both fakes, the one sent to last first, and returns the pick."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (gm/bagatelle-live-run bin "second")
    (gm/bagatelle-herdr-send "warm up" (gm/bagatelle-live-entry "second"))
    (let (offered)
      (cl-letf (((symbol-function 'completing-read)
                 (lambda (_prompt collection &rest _)
                   (setq offered (all-completions "" collection))
                   (car offered))))
        (let ((entry (gm/bagatelle-herdr-read-agent)))
          (should (= (length offered) 2))
          (should (equal (alist-get 'name entry) "second")))))))

(ert-deftest gm/bagatelle-live/picker-under-ido-has-no-empty-choice ()
  "Under ido-completing-read+, the picker leads with the agent sent to last, not \"\"."
  :tags '(live)
  (require 'ido-completing-read+)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (gm/bagatelle-live-run bin "second")
    (gm/bagatelle-herdr-send "warm up" (gm/bagatelle-live-entry "second"))
    (let ((completing-read-function #'ido-completing-read+)
          offered)
      (cl-letf (((symbol-function 'ido-completing-read)
                 (lambda (_prompt choices &rest _)
                   (setq offered choices)
                   (car choices))))
        (let ((entry (gm/bagatelle-herdr-read-agent)))
          (should-not (member "" offered))
          (should (= (length offered) 2))
          (should (equal (alist-get 'name entry) "second")))))))

(ert-deftest gm/bagatelle-live/send-shows-up-on-the-screen ()
  "Text sent with the send command is submitted and shows on the agent's screen."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (let ((entry (gm/bagatelle-live-entry "author")))
      (gm/bagatelle-herdr-send "hello from the live test" entry)
      (gm/bagatelle-live-wait-for (gm/bagatelle-live-target entry)
                                  "you said: hello from the live test"))))

(ert-deftest gm/bagatelle-live/prompt-keeps-the-draft ()
  "`herdr-agent-prompt' stashes a half-typed draft with the stash key and it comes back."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (let ((target (gm/bagatelle-live-target (gm/bagatelle-live-entry "author"))))
      (herdr-agent-send-text target "half a thought")
      (gm/bagatelle-live-wait-for target "❯ half a thought")
      (herdr-agent-prompt target "the message")
      (let ((screen (gm/bagatelle-live-wait-for
                     target "you said: the message\\(?:.\\|\n\\)*❯ half a thought")))
        (should-not (string-match-p "you said: .*half a thought" screen))))))

;; dotfiles-3r3.22.13: with a draft typed by a viewer, `herdr-agent-run'
;; made herdr-core hold the text past `herdr-request-timeout' and drop it.
(ert-deftest gm/bagatelle-live/send-keeps-a-draft ()
  "The send command delivers its text past a draft, and the draft comes back."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (gm/bagatelle-live-run bin "author")
    (let* ((entry (gm/bagatelle-live-entry "author"))
           (target (gm/bagatelle-live-target entry)))
      (herdr-agent-send-text target "half a thought")
      (gm/bagatelle-live-wait-for target "❯ half a thought")
      (gm/bagatelle-herdr-send "the message" entry)
      (let ((screen (gm/bagatelle-live-wait-for
                     target "you said: the message\\(?:.\\|\n\\)*❯ half a thought")))
        (should-not (string-match-p "you said: .*half a thought" screen))))))

(defun gm/bagatelle-live-script (bin name body)
  "Write the shell script NAME in BIN running BODY; return its file name."
  (let ((file (expand-file-name name bin)))
    (with-temp-file file (insert "#!/bin/sh\n" body "\n"))
    (set-file-modes file #o755)
    file))

(ert-deftest gm/bagatelle-live/started-chat-shows-or-says-why ()
  "A started goatbetween's chat is shown once labelled; a refused one says why.
On a real core, as the unit tests' made-up one answers: a herdr tab
labelled eca.chat=c1 shows chat c1, and one that ended shows its last
line.
Two shell scripts stand in for goatbetweens."
  :tags '(live)
  (gm/bagatelle-live-with-core
    (let* ((why "eca-herdr-goatbetween: this chat already has herdr tab t1p0")
           (refused (gm/bagatelle-live-run
                     bin "refused"
                     (gm/bagatelle-live-script
                      bin "refused" (format "sleep 0.5; echo '%s'; exit 1" why))))
           (holding (gm/bagatelle-live-run
                     bin "holding" (gm/bagatelle-live-script bin "holding" "exec sleep 30")))
           (chat (generate-new-buffer " *chat c1*"))
           (deadline (+ (float-time) gm/bagatelle-live-wait-seconds))
           shown said)
      (unwind-protect
          (cl-letf (((default-value 'features) (cons 'eca-chat features))
                    ((symbol-function 'gm/bagatelle-goatbetween--chat-by-id)
                     (lambda (id) (and (equal id "c1") chat)))
                    ((symbol-function 'pop-to-buffer)
                     (lambda (buffer &rest _) (push buffer shown) buffer))
                    ((symbol-function 'message)
                     (lambda (format &rest args) (push (apply #'format format args) said))))
            (gm/bagatelle-herdr-harness--show-when-started (herdr-server-key) refused deadline)
            (gm/bagatelle-herdr-harness--show-when-started (herdr-server-key) holding deadline)
            (sleep-for 0.5)
            (gm/bagatelle-live--hc "label" holding "eca.chat=c1")
            (while (and (not (and shown said)) (< (float-time) deadline))
              (accept-process-output nil 0.05))
            (should (equal shown (list chat)))
            (should (equal said (list why))))
        (kill-buffer chat)))))

(provide 'bagatelle--eca-herdr-beads-herdr-live-test)
;;; bagatelle--eca-herdr-beads-herdr-live-test.el ends here
