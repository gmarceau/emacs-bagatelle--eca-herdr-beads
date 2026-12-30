;;; bagatelle--eca-herdr-beads.el --- Glue for agent work: ECA pseudocode, beads ids, expand-region  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau

;; Author: Guillaume Marceau
;; URL: https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads
;; Version: 0.1.0
;; Package-Requires: ((emacs "31.1") (herdr "0.1.0"))
;; Keywords: convenience, tools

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

;; Small helpers for working with coding agents from Emacs.  This file
;; is the package's entry point: it has no code of its own and loads
;; the feature files, each with one job and one prefix.  P stands for
;; bagatelle--eca-herdr-beads:
;;
;; - P-eca-pseudocode.el (gm/bagatelle-eca-pseudocode-):
;;   `gm/bagatelle-eca-pseudocode-replace-region' asks an ECA chat to
;;   replace the region's lines with pseudocode.  Needs ECA.
;; - P-beads.el (gm/bagatelle-beads-): a `gm/bagatelle-beads-id'
;;   thing-at-point for issue ids of the bd (beads) tracker, commands
;;   that run `bd show' and `bd list' in compilation buffers, clickable
;;   ids in those buffers, and an expand-region stop on a whole id.
;;   Needs the `bd' command.
;; - P-expand-region.el (gm/bagatelle-er-): expand-region tweaks for
;;   buffers that hide markup, such as ECA chats.
;; - P-notify.el (gm/bagatelle-notify-): a desktop notification when an
;;   ECA chat waits on you.
;; - P-herdr-send.el (gm/bagatelle-herdr-): list, pick and send text to
;;   the agents running in herdr (ECA chats included), through herdr.el.
;; - P-herdr-harness.el (gm/bagatelle-herdr-harness-): the goatbetween
;;   as a herdr.el harness, so herdr.el's agent list starts, resumes and
;;   shows ECA chats.
;; - P-goatbetween.el (gm/bagatelle-goatbetween-): ECA chats as herdr-core
;;   terminals.  Needs ECA.
;; - P-keys.el (gm/bagatelle-keys-): the global key bindings.  Loaded
;;   last.
;;
;; Loading this file sets everything up, keys included; there is no
;; mode to turn on.

;;; Code:

(require 'bagatelle--eca-herdr-beads-notify)
(require 'bagatelle--eca-herdr-beads-herdr-send)
(require 'bagatelle--eca-herdr-beads-goatbetween)
(require 'bagatelle--eca-herdr-beads-herdr-harness)
(require 'bagatelle--eca-herdr-beads-eca-pseudocode)
(require 'bagatelle--eca-herdr-beads-beads)
(require 'bagatelle--eca-herdr-beads-expand-region)
(require 'bagatelle--eca-herdr-beads-keys)

(provide 'bagatelle--eca-herdr-beads)
;;; bagatelle--eca-herdr-beads.el ends here
