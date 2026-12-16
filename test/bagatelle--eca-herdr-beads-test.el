;;; bagatelle--eca-herdr-beads-test.el --- Tests for bagatelle--eca-herdr-beads  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   emacs -Q --batch -L . -l test/bagatelle--eca-herdr-beads-test.el -f ert-run-tests-batch-and-exit
;; `hc' is a fake shell script made in a temporary file.  `bd' is never
;; run: the tests fill the issue-prefix cache for a temporary directory.

;;; Code:

(require 'ert)
(require 'ert-x)
(require 'cl-lib)
(require 'compile)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads)

;;;; Helpers

(defmacro gm/bagatelle-herdr-test-with-fake-hc (script &rest body)
  "Run BODY with `gm/bagatelle-herdr-program' bound to a temporary shell SCRIPT.
Delete the script afterwards."
  (declare (indent 1))
  `(let ((gm/bagatelle-herdr-program
          (make-temp-file "fake-hc-" nil nil (concat "#!/bin/sh\n" ,script))))
     (unwind-protect
         (progn (set-file-modes gm/bagatelle-herdr-program #o755) ,@body)
       (delete-file gm/bagatelle-herdr-program))))

(defun gm/bagatelle-herdr-test-wait (process)
  "Wait until PROCESS's sentinel has finished: its buffer is killed.
Fail the test after 10 seconds."
  (with-timeout (10 (ert-fail "hc did not finish"))
    (while (buffer-live-p (process-buffer process))
      (accept-process-output nil 0.05))))

;;;; herdr: claude-terminals and read-pseudocode-terminal

(defconst gm/bagatelle-herdr-test-hc-ls
  "echo '{\"terminals\":[
 {\"address\":\"t2\",\"agent\":\"claude-code\",\"state\":\"live\",\"where\":\"proj / Author\"},
 {\"address\":\"t3\",\"agent\":\"zsh\",\"state\":\"live\",\"where\":\"proj / Shell\"},
 {\"address\":\"t4\",\"agent\":\"claude-code\",\"state\":\"finished\",\"where\":\"proj / Old\"},
 {\"address\":\"t5\",\"agent\":null,\"state\":\"live\",\"where\":null},
 {\"address\":\"t6\",\"agent\":\"claude-code\",\"state\":\"live\",\"where\":\"proj / Planner\"}]}'"
  "A fake `hc' that lists terminals.")

(defun gm/bagatelle-herdr-test-read-terminal (input)
  "Call `gm/bagatelle-herdr-read-pseudocode-terminal', answering INPUT.
Return the result and the arguments of `completing-read'."
  (let (args)
    (cl-letf (((symbol-function 'completing-read)
               (lambda (&rest rest)
                 (setq args rest)
                 (if (equal input "") (or (nth 6 rest) "") input))))
      (list (gm/bagatelle-herdr-read-pseudocode-terminal) args))))

(ert-deftest gm/bagatelle-herdr-claude-terminals/live-claude-terminals-only ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (should (equal (gm/bagatelle-herdr-claude-terminals)
                   '(("t2" . "proj / Author") ("t6" . "proj / Planner"))))))

(ert-deftest gm/bagatelle-herdr-claude-terminals/hc-failure-is-user-error ()
  (gm/bagatelle-herdr-test-with-fake-hc "echo 'herdr is not running' >&2; exit 1"
    (should-error (gm/bagatelle-herdr-claude-terminals) :type 'user-error)))

(ert-deftest gm/bagatelle-herdr-read-pseudocode-terminal/default-is-a-candidate ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let* ((gm/bagatelle-herdr-pseudocode-terminal "t6")
           (args (cadr (gm/bagatelle-herdr-test-read-terminal ""))))
      (should (equal (nth 6 args) "t6 proj / Planner"))
      (should (member (nth 6 args) (nth 1 args))))))

(ert-deftest gm/bagatelle-herdr-read-pseudocode-terminal/tab-name-finds-terminal ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((candidates (nth 1 (cadr (gm/bagatelle-herdr-test-read-terminal "t2")))))
      (should (equal (completion-substring-all-completions "Planner" candidates nil 7)
                     '("t6 proj / Planner" . 0))))))

(ert-deftest gm/bagatelle-herdr-read-pseudocode-terminal/empty-input-without-default-is-user-error ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((gm/bagatelle-herdr-pseudocode-terminal nil))
      (should-error (gm/bagatelle-herdr-test-read-terminal "") :type 'user-error))))

(ert-deftest gm/bagatelle-herdr-read-pseudocode-terminal/returns-bare-address ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-ls
    (let ((gm/bagatelle-herdr-pseudocode-terminal "t6"))
      (should (equal (car (gm/bagatelle-herdr-test-read-terminal "t2 proj / Author")) "t2"))
      (should (equal gm/bagatelle-herdr-pseudocode-terminal "t2")))))

;;;; herdr: replace-with-pseudocode

(defconst gm/bagatelle-herdr-test-hc-send
  "out=$(printf '%s' \"$6\" | sed 's/.* to \\(.*\\)\\.$/\\1/')
printf '%s' \"$6\" > \"${REQUEST_FILE:-/dev/null}\"
printf 'pseudo\\n' > \"$out\""
  "A fake `hc send' that writes \"pseudo\" to the output file.
It saves the request text in $REQUEST_FILE when that is set.")

(defmacro gm/bagatelle-herdr-test-with-request-file (&rest body)
  "Run BODY with $REQUEST_FILE set to a temporary file, bound to `request-file'."
  `(let ((request-file (make-temp-file "pseudocode-request-")))
     (unwind-protect
         (with-environment-variables (("REQUEST_FILE" request-file))
           ,@body)
       (delete-file request-file))))

(defun gm/bagatelle-herdr-test-pseudocode (text beg end)
  "Run the replace command on lines BEG to END of a buffer with TEXT.
BEG and END are line numbers.  Return the buffer's text when done."
  (with-temp-buffer
    (insert text)
    (let ((process (gm/bagatelle-herdr-replace-with-pseudocode
                    (progn (goto-char (point-min)) (line-beginning-position beg))
                    (progn (goto-char (point-min)) (line-beginning-position end))
                    "t6")))
      (gm/bagatelle-herdr-test-wait process)
      (buffer-string))))

(ert-deftest gm/bagatelle-herdr-replace-with-pseudocode/replaces-full-lines ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-send
    (should (equal (gm/bagatelle-herdr-test-pseudocode "a\nb\nc\nd\n" 2 4)
                   "a\npseudo\nd\n"))))

(ert-deftest gm/bagatelle-herdr--make-request/expands-to-full-lines ()
  (with-temp-buffer
    (insert "one\ntwo\nthree\n")
    (let ((request (gm/bagatelle-herdr--make-request 6 10 "t6")))
      (should (= (gm/bagatelle-herdr--request-start request) 5))
      (should (= (gm/bagatelle-herdr--request-stop request) 15))
      (should (equal (gm/bagatelle-herdr--request-newline request) "\n")))))

(ert-deftest gm/bagatelle-herdr--make-request/line-numbers-ignore-narrowing ()
  (with-temp-buffer
    (insert "1\n2\n3\n4\n5\n")
    (narrow-to-region 5 (point-max))
    (let ((request (gm/bagatelle-herdr--make-request 7 9 "t6")))
      (should (= (gm/bagatelle-herdr--request-first-line request) 4))
      (should (= (gm/bagatelle-herdr--request-last-line request) 4)))))

(ert-deftest gm/bagatelle-herdr--make-request/last-line-without-newline ()
  (with-temp-buffer
    (insert "a\nb")
    (should (equal (gm/bagatelle-herdr--request-newline
                    (gm/bagatelle-herdr--make-request 3 4 "t6"))
                   ""))))

(ert-deftest gm/bagatelle-herdr--pseudocode-prompt/names-files-and-lines ()
  (with-temp-buffer
    (insert "a\nb\n")
    (setq buffer-file-name "/tmp/x.el")
    (let ((request (gm/bagatelle-herdr--make-request 3 5 "t6")))
      (setf (gm/bagatelle-herdr--request-input request) "/tmp/in.el"
            (gm/bagatelle-herdr--request-output request) "/tmp/out.txt")
      (should (equal (gm/bagatelle-herdr--pseudocode-prompt request)
                     "/pseudocode the code in /tmp/in.el, lines 2-2 of /tmp/x.el. Write only the pseudocode to /tmp/out.txt.")))
    (set-buffer-modified-p nil)
    (setq buffer-file-name nil)))

(ert-deftest gm/bagatelle-herdr--pseudocode-prompt/no-file-name-for-non-file-buffer ()
  (with-temp-buffer
    (insert "a\n")
    (let ((request (gm/bagatelle-herdr--make-request 1 2 "t6")))
      (setf (gm/bagatelle-herdr--request-input request) "/tmp/in.txt"
            (gm/bagatelle-herdr--request-output request) "/tmp/out.txt")
      (should (equal (gm/bagatelle-herdr--pseudocode-prompt request)
                     "/pseudocode the code in /tmp/in.txt. Write only the pseudocode to /tmp/out.txt.")))))

(ert-deftest gm/bagatelle-herdr--pseudocode-prompt/command-is-customizable ()
  (with-temp-buffer
    (insert "a\n")
    (let ((gm/bagatelle-herdr-pseudocode-command "/sketch")
          (request (gm/bagatelle-herdr--make-request 1 2 "t6")))
      (setf (gm/bagatelle-herdr--request-input request) "/tmp/in.txt"
            (gm/bagatelle-herdr--request-output request) "/tmp/out.txt")
      (should (string-prefix-p "/sketch the code in "
                               (gm/bagatelle-herdr--pseudocode-prompt request))))))

(ert-deftest gm/bagatelle-herdr-replace-with-pseudocode/read-only-while-waiting ()
  (gm/bagatelle-herdr-test-with-fake-hc (concat "sleep 0.3\n" gm/bagatelle-herdr-test-hc-send)
    (with-temp-buffer
      (insert "a\n")
      (let ((process (gm/bagatelle-herdr-replace-with-pseudocode 1 2 "t6")))
        (should buffer-read-only)
        (gm/bagatelle-herdr-test-wait process)
        (should-not buffer-read-only)))))

(ert-deftest gm/bagatelle-herdr-replace-with-pseudocode/read-only-buffer-is-refused ()
  (with-temp-buffer
    (insert "a\n")
    (setq buffer-read-only t)
    (should-error (gm/bagatelle-herdr-replace-with-pseudocode 1 2 "t6")
                  :type 'buffer-read-only)))

(ert-deftest gm/bagatelle-herdr-replace-with-pseudocode/hc-failure-keeps-lines-and-reports ()
  (gm/bagatelle-herdr-test-with-fake-hc "echo 'unknown terminal t6'; exit 2"
    (ert-with-message-capture messages
      (should (equal (gm/bagatelle-herdr-test-pseudocode "a\nb\n" 1 2) "a\nb\n"))
      (should (string-match-p "No pseudocode .* hc: unknown terminal t6" messages)))))

(ert-deftest gm/bagatelle-herdr-replace-with-pseudocode/deletes-temp-files-and-process-buffer ()
  (gm/bagatelle-herdr-test-with-fake-hc gm/bagatelle-herdr-test-hc-send
    (gm/bagatelle-herdr-test-with-request-file
     (gm/bagatelle-herdr-test-pseudocode "a\n" 1 2)
     (let ((request (with-temp-buffer (insert-file-contents request-file) (buffer-string))))
       (should (string-match "code in \\(.*\\)\\. Write .* to \\(.*\\)\\.$" request))
       (should-not (file-exists-p (match-string 1 request)))
       (should-not (file-exists-p (match-string 2 request)))))))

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

;;; bagatelle--eca-herdr-beads-test.el ends here
