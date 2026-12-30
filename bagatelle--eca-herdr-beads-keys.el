;;; bagatelle--eca-herdr-beads-keys.el --- The package's global key bindings  -*- lexical-binding: t -*-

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

;; Binds, when it loads, C-c f b and C-c f B (bead at point, bead by
;; completion), C-c e h (send to a herdr agent), and M-= and M-+
;; (expand-region).  C-c f and C-c e are made prefix keys, or an error
;; says which command holds them.  Prefix gm/bagatelle-keys-.  It
;; requires the files whose commands it binds; expand-region, a
;; separate package, is autoloaded.

;;; Code:

(require 'bagatelle--eca-herdr-beads-beads)
(require 'bagatelle--eca-herdr-beads-herdr-send)

;; The author's keys, bound when the file loads.  expand-region is a
;; separate package: the autoloads make its two keys load it on first
;; use even where it has no autoloads of its own.
(autoload 'er/expand-region "expand-region" nil t)
(autoload 'er/contract-region "expand-region" nil t)

(defun gm/bagatelle-keys--ensure-prefix (key)
  "Make KEY a prefix key in the global map, or signal an error.
A key that is unbound becomes a prefix key; one that already is a
prefix key is left alone.  A key bound to a command is an error that
names the command, and nothing is changed: unbind it first, or move
it, then load this package again."
  (let ((old (keymap-lookup (current-global-map) key)))
    ;; A number means a shorter prefix of KEY is unbound or is a command:
    ;; `keymap-global-set' then creates it, or fails by itself.
    (cond ((or (null old) (numberp old))
           (keymap-global-set key (make-sparse-keymap)))
          ((keymapp old))
          (t (error "%s is bound to `%s'; this package needs it as a prefix key for its own keys (unbind or move it, then load the package again)"
                    key old)))))

(gm/bagatelle-keys--ensure-prefix "C-c f")
(gm/bagatelle-keys--ensure-prefix "C-c e")
(keymap-global-set "C-c f b" #'gm/bagatelle-beads-show-bead-at-point)
(keymap-global-set "C-c f B" #'gm/bagatelle-beads-show-bead)
(keymap-global-set "C-c e h" #'gm/bagatelle-herdr-send)
(keymap-global-set "M-=" #'er/expand-region)
(keymap-global-set "M-+" #'er/contract-region)

(provide 'bagatelle--eca-herdr-beads-keys)
;;; bagatelle--eca-herdr-beads-keys.el ends here
