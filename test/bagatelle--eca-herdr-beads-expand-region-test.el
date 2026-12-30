;;; bagatelle--eca-herdr-beads-expand-region-test.el --- Tests for bagatelle--eca-herdr-beads-expand-region  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test

;;; Code:

(require 'ert)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-expand-region)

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

(provide 'bagatelle--eca-herdr-beads-expand-region-test)
;;; bagatelle--eca-herdr-beads-expand-region-test.el ends here
