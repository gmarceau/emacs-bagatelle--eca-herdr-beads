;;; bagatelle--eca-herdr-beads-beads-test.el --- Tests for bagatelle--eca-herdr-beads-beads  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test
;; `bd' is never run: the tests fill the issue-prefix cache for a
;; temporary directory.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'compile)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-beads)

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

(provide 'bagatelle--eca-herdr-beads-beads-test)
;;; bagatelle--eca-herdr-beads-beads-test.el ends here
