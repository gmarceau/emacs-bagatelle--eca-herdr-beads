;;; bagatelle--eca-herdr-beads-test.el --- Tests for bagatelle--eca-herdr-beads  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   emacs -Q --batch -L . -l test/bagatelle--eca-herdr-beads-test.el -f ert-run-tests-batch-and-exit
;; `hc' is a fake shell script made in a temporary file.  ECA is never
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

;;;; herdr (bagatelle--eca-herdr-beads-herdr.el, not used yet)

(defmacro gm/bagatelle-herdr-test-with-fake-hc (script &rest body)
  "Run BODY with `gm/bagatelle-herdr-program' bound to a temporary shell SCRIPT.
Delete the script afterwards."
  (declare (indent 1))
  `(let ((gm/bagatelle-herdr-program
          (make-temp-file "fake-hc-" nil nil (concat "#!/bin/sh\n" ,script))))
     (unwind-protect
         (progn (set-file-modes gm/bagatelle-herdr-program #o755) ,@body)
       (delete-file gm/bagatelle-herdr-program))))

(defconst gm/bagatelle-herdr-test-hc-ls
  "echo '{\"terminals\":[
 {\"address\":\"t2\",\"agent\":\"claude-code\",\"state\":\"live\",\"where\":\"proj / Author\"},
 {\"address\":\"t3\",\"agent\":\"zsh\",\"state\":\"live\",\"where\":\"proj / Shell\"},
 {\"address\":\"t4\",\"agent\":\"claude-code\",\"state\":\"finished\",\"where\":\"proj / Old\"},
 {\"address\":\"t5\",\"agent\":null,\"state\":\"live\",\"where\":null},
 {\"address\":\"t6\",\"agent\":\"claude-code\",\"state\":\"live\",\"where\":\"proj / Planner\"}]}'"
  "A fake `hc' that lists terminals.")

(defun gm/bagatelle-herdr-test-read-terminal (input)
  "Call `gm/bagatelle-herdr-read-claude-terminal', answering INPUT.
Return the result and the arguments of `completing-read'."
  (let (args)
    (cl-letf (((symbol-function 'completing-read)
               (lambda (&rest rest)
                 (setq args rest)
                 (if (equal input "") (or (nth 6 rest) "") input))))
      (list (gm/bagatelle-herdr-read-claude-terminal) args))))

(ert-deftest gm/bagatelle-herdr-claude-terminals/live-claude-terminals-only ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (should (equal (gm/bagatelle-herdr-claude-terminals)
                   '(("t2" . "proj / Author") ("t6" . "proj / Planner"))))))

(ert-deftest gm/bagatelle-herdr-claude-terminals/hc-failure-is-user-error ()
  (gm/bagatelle-herdr-test-with-fake-hc "echo 'herdr is not running' >&2; exit 1"
    (should-error (gm/bagatelle-herdr-claude-terminals) :type 'user-error)))

(ert-deftest gm/bagatelle-herdr-read-claude-terminal/default-is-a-candidate ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let* ((gm/bagatelle-herdr-claude-terminal "t6")
           (args (cadr (gm/bagatelle-herdr-test-read-terminal ""))))
      (should (equal (nth 6 args) "t6 proj / Planner"))
      (should (member (nth 6 args) (nth 1 args))))))

(ert-deftest gm/bagatelle-herdr-read-claude-terminal/tab-name-finds-terminal ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((candidates (nth 1 (cadr (gm/bagatelle-herdr-test-read-terminal "t2")))))
      (should (equal (completion-substring-all-completions "Planner" candidates nil 7)
                     '("t6 proj / Planner" . 0))))))

(ert-deftest gm/bagatelle-herdr-read-claude-terminal/empty-input-without-default-is-user-error ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((gm/bagatelle-herdr-claude-terminal nil))
      (should-error (gm/bagatelle-herdr-test-read-terminal "") :type 'user-error))))

(ert-deftest gm/bagatelle-herdr-read-claude-terminal/returns-bare-address ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((gm/bagatelle-herdr-claude-terminal "t6"))
      (should (equal (car (gm/bagatelle-herdr-test-read-terminal "t2 proj / Author")) "t2"))
      (should (equal gm/bagatelle-herdr-claude-terminal "t2")))))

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
            (should-not (buffer-local-value 'eca-chat-finished-hook chat-a))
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
        (should-not (buffer-local-value 'eca-chat-finished-hook chat-a))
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

;;; bagatelle--eca-herdr-beads-test.el ends here
