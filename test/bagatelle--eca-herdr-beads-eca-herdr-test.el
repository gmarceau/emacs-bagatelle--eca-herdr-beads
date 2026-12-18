;;; bagatelle--eca-herdr-beads-eca-herdr-test.el --- Unit tests for the eca-herdr bridge  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Layer 1 for bagatelle--eca-herdr-beads-eca-herdr.el: ECA is never
;; loaded, and the registry lives in a temporary directory.  Run from
;; the repo root with `task test'.

;;; Code:

(require 'ert)
(require 'json)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-eca-herdr)

(defmacro gm/bagatelle-eca-herdr-test-with-registry (&rest body)
  "Run BODY with the registry in a fresh temporary directory."
  (declare (indent 0) (debug t))
  `(let ((gm/bagatelle-eca-herdr-registry-dir
          (file-name-as-directory (make-temp-file "eca-herdr-test-" t))))
     (unwind-protect (progn ,@body)
       (delete-directory gm/bagatelle-eca-herdr-registry-dir t))))

(defun gm/bagatelle-eca-herdr-test-read-json (file)
  "Return FILE's JSON as an alist with symbol keys."
  (let ((json-object-type 'alist) (json-array-type 'list))
    (json-read-file file)))

(ert-deftest gm/bagatelle-eca-herdr-check-name/valid-and-invalid ()
  (should (equal (gm/bagatelle-eca-herdr--check-name "kid-1") "kid-1"))
  (should-error (gm/bagatelle-eca-herdr--check-name "Has Space"))
  (should-error (gm/bagatelle-eca-herdr--check-name nil)))

(ert-deftest gm/bagatelle-eca-herdr-registry/round-trip-and-drop ()
  (gm/bagatelle-eca-herdr-test-with-registry
    (should-not (gm/bagatelle-eca-herdr--registry-read))
    (gm/bagatelle-eca-herdr--registry-write
     (list (cons "kid" (list :state "live" :turns-done 0))))
    (should (equal (gm/bagatelle-eca-herdr--entry "kid")
                   '(:state "live" :turns-done 0)))
    (gm/bagatelle-eca-herdr--update-entry
     "kid" (lambda (entry) (plist-put entry :turns-done 1)))
    (should (equal (plist-get (gm/bagatelle-eca-herdr--entry "kid") :turns-done) 1))
    (gm/bagatelle-eca-herdr--update-entry "kid" #'ignore)
    (should-not (gm/bagatelle-eca-herdr--entry "kid"))))

(ert-deftest gm/bagatelle-eca-herdr-status/unknown-terminal-is-not-live ()
  (gm/bagatelle-eca-herdr-test-with-registry
    (let ((out (expand-file-name "out.json" gm/bagatelle-eca-herdr-registry-dir)))
      (should-not (gm/bagatelle-eca-herdr-status "nobody" out))
      (should (equal (gm/bagatelle-eca-herdr-test-read-json out) '((live)))))))

(ert-deftest gm/bagatelle-eca-herdr-rm/error-goes-to-the-result-file ()
  (gm/bagatelle-eca-herdr-test-with-registry
    (let ((out (expand-file-name "out.json" gm/bagatelle-eca-herdr-registry-dir)))
      (gm/bagatelle-eca-herdr-rm "nobody" out)
      (should (equal (alist-get 'message (alist-get 'error (gm/bagatelle-eca-herdr-test-read-json out)))
                     "No terminal nobody")))))

(provide 'bagatelle--eca-herdr-beads-eca-herdr-test)
;;; bagatelle--eca-herdr-beads-eca-herdr-test.el ends here
