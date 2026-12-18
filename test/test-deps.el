;;; test-deps.el --- Put herdr.el and its dependencies on the load path  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Loaded first by every batch run of the Taskfile.  herdr.el comes from
;; a checkout: $HERDR_EL_DIR, by default ~/code/srnnkls-herdr.el.  Its
;; dependencies (transient, magit-section and theirs) come from the
;; newest copy of each in $HERDR_ELPA_DIR, by default ~/.emacs.d/elpa.
;; So do ido-completing-read+ and memoize, which the package does not
;; need but the tests of its ido-completing-read+ setting load.
;; Nothing is installed or downloaded.

;;; Code:

(setq load-prefer-newer t)

(defun gm/bagatelle-test-deps-newest (elpa package)
  "Return the newest PACKAGE directory in ELPA, or nil."
  (car (last (sort (seq-filter #'file-directory-p
                               (file-expand-wildcards
                                (expand-file-name (concat package "-[0-9]*") elpa)))
                   #'string-version-lessp))))

(let ((herdr (expand-file-name (or (getenv "HERDR_EL_DIR") "~/code/srnnkls-herdr.el")))
      (elpa (expand-file-name (or (getenv "HERDR_ELPA_DIR") "~/.emacs.d/elpa"))))
  (unless (file-exists-p (expand-file-name "herdr.el" herdr))
    (error "No herdr.el in %s: set HERDR_EL_DIR to a checkout of herdr.el" herdr))
  (dolist (package '("compat" "cond-let" "llama" "magit-section" "transient"
                     "memoize" "ido-completing-read+"))
    (let ((dir (gm/bagatelle-test-deps-newest elpa package)))
      (unless dir
        (error "No %s package in %s: set HERDR_ELPA_DIR or install it" package elpa))
      (add-to-list 'load-path dir)))
  (add-to-list 'load-path herdr))

(provide 'test-deps)
;;; test-deps.el ends here
