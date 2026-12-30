;;; bagatelle--eca-herdr-beads-expand-region.el --- Expand-region tweaks where markup is hidden  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau

;; Author: Guillaume Marceau
;; URL: https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads

;; This program is free software; you can redistribute it and/or modify
;; it under the terms of the GNU General Public License as published by
;; the Free Software Foundation, either version 3 of the License, or
;; (at your option) any later version.

;; This program is distributed in the hope that it will be useful,
;; but WITHOUT ANY WARRANTY; without even the implied warranty of
;; MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
;; GNU General Public License for more details.

;; You should have received a copy of the GNU General Public License
;; along with this program.  If not, see <https://www.gnu.org/licenses/>.

;;; Commentary:

;; Advice on expand-region for buffers that hide markup, such as ECA
;; chats: start from the name inside \=`name\=`, and keep point where
;; expand-region put it.  Prefix gm/bagatelle-er-.  Installed once
;; expand-region loads; expand-region itself is not required.

;;; Code:


(defun gm/bagatelle-er--skip-opening-backtick (&rest _)
  "Move point from the opening backtick of \=`name\=` onto the name.
Then expand-region starts with the word or symbol, as it does with
point on the first character, instead of jumping to the paragraph.
Do nothing when the region is active, or in Lisp modes, where
\=`foo\=' is quoting.

This is before advice on `er--expand-region-1'."
  (when (and (not (use-region-p))
             (not (derived-mode-p 'lisp-data-mode))
             (eq (char-after) ?`)
             (memq (char-syntax (or (char-after (1+ (point))) ?\s)) '(?w ?_)))
    (forward-char)))

(defun gm/bagatelle-er--keep-point (&rest _)
  "Keep point where expand-region put it, even next to invisible markup.
Where markup is hidden (an ECA chat, `markdown-hide-markup'), the
command loop would move point off the edge of an invisible backtick,
and the next expansion would start from \=`eca instead of eca and
skip the symbol.

This is after advice on `er/expand-region' and `er/contract-region'."
  (setq disable-point-adjustment t))

(with-eval-after-load 'expand-region-core
  (advice-add 'er--expand-region-1 :before #'gm/bagatelle-er--skip-opening-backtick)
  (advice-add 'er/expand-region :after #'gm/bagatelle-er--keep-point)
  (advice-add 'er/contract-region :after #'gm/bagatelle-er--keep-point))

(provide 'bagatelle--eca-herdr-beads-expand-region)
;;; bagatelle--eca-herdr-beads-expand-region.el ends here
