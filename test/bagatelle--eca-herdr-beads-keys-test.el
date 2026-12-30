;;; bagatelle--eca-herdr-beads-keys-test.el --- Tests for bagatelle--eca-herdr-beads-keys  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Run from the repo root:
;;   task test

;;; Code:

(require 'ert)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-keys)

(ert-deftest gm/bagatelle-beads-test-keys/bound-at-load ()
  (should (eq (keymap-global-lookup "C-c f b") #'gm/bagatelle-beads-show-bead-at-point))
  (should (eq (keymap-global-lookup "C-c f B") #'gm/bagatelle-beads-show-bead))
  (should (eq (keymap-global-lookup "C-c e h") #'gm/bagatelle-herdr-send))
  (should (eq (keymap-global-lookup "M-=") #'er/expand-region))
  (should (eq (keymap-global-lookup "M-+") #'er/contract-region)))

(defmacro gm/bagatelle-keys-test--with-global-map (&rest body)
  "Run BODY with an empty global map, and restore the real one after."
  (declare (indent 0))
  `(let ((saved (current-global-map)))
     (unwind-protect
         (progn (use-global-map (make-sparse-keymap)) ,@body)
       (use-global-map saved))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/unbound-becomes-prefix ()
  (gm/bagatelle-keys-test--with-global-map
    (gm/bagatelle-keys--ensure-prefix "C-c f")
    (should (keymapp (keymap-global-lookup "C-c f")))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/prefix-is-left-alone ()
  (gm/bagatelle-keys-test--with-global-map
    (keymap-global-set "C-c f x" #'ignore)
    (gm/bagatelle-keys--ensure-prefix "C-c f")
    (should (eq (keymap-global-lookup "C-c f x") #'ignore))))

(ert-deftest gm/bagatelle-beads-test-ensure-prefix/command-is-an-error ()
  (gm/bagatelle-keys-test--with-global-map
    (keymap-global-set "C-c f" #'ignore)
    (let ((err (should-error (gm/bagatelle-keys--ensure-prefix "C-c f"))))
      (should (string-match-p "C-c f is bound to .ignore." (cadr err))))
    (should (eq (keymap-global-lookup "C-c f") #'ignore))))

(provide 'bagatelle--eca-herdr-beads-keys-test)
;;; bagatelle--eca-herdr-beads-keys-test.el ends here
