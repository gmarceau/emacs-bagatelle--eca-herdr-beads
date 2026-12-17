;;; bagatelle--eca-herdr-beads-notify.el --- Notify when an ECA chat waits on you  -*- lexical-binding: t -*-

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

;; A desktop notification when an ECA chat needs you: a tool call
;; waits for your approval, the agent asks a question (the ask_user
;; tool), or the chat's turn ends.  The body is the question, or the tool and its main argument
;; ("shell_command: rm -rf build"); the subtitle is the workspace
;; folder's name.
;;
;; It runs inside Emacs, from ECA's own hooks, with no external
;; process but the notifier:
;; - `eca-chat-tool-call-functions' (public) sees each tool call that
;;   asks for approval (`:manualApproval').
;; - `eca-chat-handle-ask-question' (public) shows a question; advice
;;   after it notifies with the question's text.
;; - `eca-chat-finished-hook' (public) runs when a chat's turn ends;
;;   `gm/bagatelle-notify-on-finish' says when that notifies.
;; One tool call notifies once, even when it is first approved and then
;; asks its question.
;;
;; On macOS the notification goes through osascript, started as an
;; asynchronous process so Emacs never waits.  Elsewhere set
;; `gm/bagatelle-notify-function'.  Every failure is swallowed: a
;; notification never breaks a chat.
;;
;; `bagatelle--eca-herdr-beads' loads this file; loading it sets up the
;; hooks once ECA's chat loads.

;;; Code:

(require 'seq)
(require 'subr-x)

(defgroup gm/bagatelle-notify nil
  "Notify when an ECA chat waits on you."
  :group 'tools
  :prefix "gm/bagatelle-notify-")

(defcustom gm/bagatelle-notify-title "ECA"
  "Title of the notifications."
  :type 'string)

(defcustom gm/bagatelle-notify-sound "Morse"
  "Name of the macOS sound played with a notification, or nil for none.
The names are those in System Settings > Sound, such as \"Glass\"."
  :type '(choice (string :tag "Sound name") (const :tag "No sound" nil)))

(defcustom gm/bagatelle-notify-body-max 160
  "Longest body, in characters; a longer one is cut and ends in \"...\"."
  :type 'integer)

(defcustom gm/bagatelle-notify-function
  (if (eq system-type 'darwin) #'gm/bagatelle-notify-osascript #'ignore)
  "Function that shows a notification.
It is called with TITLE, SUBTITLE and BODY, all strings.  It should
return quickly; errors are ignored.  The default is
`gm/bagatelle-notify-osascript' on macOS, and `ignore' elsewhere."
  :type 'function)

(defcustom gm/bagatelle-notify-on-finish 'background
  "When the end of a chat's turn shows a notification.
- `off': never.
- `background': when no frame of this Emacs has the keyboard focus,
  as `frame-focus-state' reports it.  The macOS (NS) build reports it
  correctly.  A frame that cannot tell, such as a terminal frame
  (it reports `unknown'), counts as not focused: an Emacs with only
  terminal frames notifies at every turn end.
- `hidden': when the chat buffer is in no window of a visible frame.
  A chat shown in a frame that is visible but behind another app
  counts as shown, and does not notify.
- `always': at every turn end.
The body is \"Finished\" and the chat's title.  A turn you stopped
does not notify, nor one followed at once by a queued prompt (the chat
keeps working).  ECA gives Emacs no sign of a turn that ended on an
error: that end notifies like a normal one."
  :type '(choice (const :tag "Off" off)
                 (const :tag "When Emacs is in the background" background)
                 (const :tag "When the chat buffer is not visible" hidden)
                 (const :tag "Always" always)))

(defvar gm/bagatelle-notify--notified-ids nil
  "Ids of the latest tool calls already notified, newest first.
Keeps one tool call from notifying twice: once for its approval and
again for its question.")

(defconst gm/bagatelle-notify--notified-ids-max 100
  "How many ids `gm/bagatelle-notify--notified-ids' keeps.")

;; ECA's, defined when eca-chat loads.  `eca--session-workspace-folders'
;; is internal to ECA: there is no public way to get a session's folder.
(declare-function eca--session-workspace-folders "eca-util" (session))
(declare-function eca-chat-status "eca-chat" (buffer))
;; Internal to ECA too: the hook does not say how the turn ended, and
;; the titles have no public reader that returns nil for no title.
(defvar eca-chat--chat-loading)
(defvar eca-chat--title)
(defvar eca-chat--custom-title)

(defvar-local gm/bagatelle-notify--turn-end nil
  "What this chat's turn end has done so far.
nil while a turn runs, `stopped' when you stopped it, `notified' once
its end was notified.  A new turn sets it back to nil.")

;;;; The message

(defun gm/bagatelle-notify--question (name arguments)
  "Return the question of tool NAME called with ARGUMENTS, or nil.
Only the ask_user tool has one.  ARGUMENTS is a plist."
  (when (and (equal name "ask_user") (plistp arguments))
    (let ((question (plist-get arguments :question)))
      (and (stringp question) (not (string-empty-p question)) question))))

(defun gm/bagatelle-notify--tool-summary (name server arguments)
  "Return \"NAME: ARG\" for tool NAME of SERVER called with ARGUMENTS.
ARG is the first of the command, path, pattern and url arguments that
is set; with none, return NAME alone.  NAME is \"SERVER/NAME\" when
SERVER is not \"eca\", as for MCP tools."
  (let* ((name (or name ""))
         (name (if (and (stringp server) (not (string-empty-p server))
                        (not (equal server "eca")))
                   (format "%s/%s" server name)
                 name))
         (arg (and (plistp arguments)
                   (seq-some (lambda (key)
                               (let ((value (plist-get arguments key)))
                                 (and value (not (equal value "")) value)))
                             '(:command :path :pattern :url)))))
    (if arg (format "%s: %s" name arg) name)))

(defun gm/bagatelle-notify-message (content)
  "Return the notification body for tool call CONTENT, or nil for none.
CONTENT is ECA's tool call plist.  Only a \"toolCallRun\" that asks
for approval gets a body: the question for ask_user, otherwise the
tool summary of `gm/bagatelle-notify--tool-summary'."
  (when (and (plistp content)
             (equal (plist-get content :type) "toolCallRun")
             (plist-get content :manualApproval))
    (let ((name (plist-get content :name))
          (arguments (plist-get content :arguments)))
      (or (gm/bagatelle-notify--question name arguments)
          (gm/bagatelle-notify--tool-summary name (plist-get content :server) arguments)))))

(defun gm/bagatelle-notify--shorten (text)
  "Return TEXT on one line, cut at `gm/bagatelle-notify-body-max' characters.
Runs of whitespace become one space; a cut text ends in \"...\"."
  (let ((flat (string-join (split-string text) " ")))
    (if (> (length flat) gm/bagatelle-notify-body-max)
        (concat (substring flat 0 gm/bagatelle-notify-body-max) "...")
      flat)))

(defun gm/bagatelle-notify--workspace-name (directory)
  "Return the last folder name of DIRECTORY, or \"\" when it is nil."
  (if (and (stringp directory) (not (string-empty-p directory)))
      (file-name-nondirectory (directory-file-name directory))
    ""))

;;;; macOS: osascript

(defun gm/bagatelle-notify--applescript-escape (text)
  "Return TEXT for an AppleScript string literal between double quotes.
Line breaks become spaces, backslashes are doubled and double quotes
get a backslash."
  (thread-last text
               (replace-regexp-in-string "\r\n\\|[\r\n]" " ")
               (string-replace "\\" "\\\\")
               (string-replace "\"" "\\\"")))

(defun gm/bagatelle-notify--osascript-script (title subtitle body)
  "Return the AppleScript that shows BODY under TITLE and SUBTITLE.
It plays `gm/bagatelle-notify-sound' when that is set."
  (concat (format "display notification \"%s\" with title \"%s\" subtitle \"%s\""
                  (gm/bagatelle-notify--applescript-escape body)
                  (gm/bagatelle-notify--applescript-escape title)
                  (gm/bagatelle-notify--applescript-escape subtitle))
          (if gm/bagatelle-notify-sound
              (format " sound name \"%s\""
                      (gm/bagatelle-notify--applescript-escape gm/bagatelle-notify-sound))
            "")))

(defun gm/bagatelle-notify-osascript (title subtitle body)
  "Show a macOS notification of BODY under TITLE and SUBTITLE.
Start osascript and return at once, without waiting for it."
  (make-process :name "gm/bagatelle-notify"
                :command (list "osascript" "-e"
                               (gm/bagatelle-notify--osascript-script title subtitle body))
                :buffer nil
                :connection-type 'pipe
                :noquery t
                :sentinel #'ignore))

;;;; Sending

(defun gm/bagatelle-notify--send (id subtitle body)
  "Notify BODY under SUBTITLE, unless tool call ID was notified already.
ID may be nil, for a notification with no tool call.  Swallow every
error."
  (condition-case nil
      (unless (and id (member id gm/bagatelle-notify--notified-ids))
        (when id
          (push id gm/bagatelle-notify--notified-ids)
          (setq gm/bagatelle-notify--notified-ids
                (seq-take gm/bagatelle-notify--notified-ids
                          gm/bagatelle-notify--notified-ids-max)))
        (funcall gm/bagatelle-notify-function
                 gm/bagatelle-notify-title
                 (or subtitle "")
                 (gm/bagatelle-notify--shorten body)))
    (error nil)))

(defun gm/bagatelle-notify--on-tool-call (_session content)
  "Notify when tool call CONTENT waits for approval.
For `eca-chat-tool-call-functions', which runs it in the chat buffer,
whose `default-directory' is the session's workspace folder."
  (condition-case nil
      (when-let* ((body (gm/bagatelle-notify-message content)))
        (gm/bagatelle-notify--send (plist-get content :id)
                                   (gm/bagatelle-notify--workspace-name default-directory)
                                   body))
    (error nil)))

(defun gm/bagatelle-notify--on-ask-question (session _request params)
  "Notify with the question of PARAMS asked in SESSION.
Advice after `eca-chat-handle-ask-question'."
  (condition-case nil
      (let ((question (plist-get params :question)))
        (when (and (stringp question) (not (string-empty-p question)))
          (gm/bagatelle-notify--send
           (plist-get params :toolCallId)
           (gm/bagatelle-notify--workspace-name
            (and (fboundp 'eca--session-workspace-folders)
                 (car (eca--session-workspace-folders session))))
           question)))
    (error nil)))

;;;; The end of a turn

(defun gm/bagatelle-notify--emacs-focused-p ()
  "Return non-nil when a frame of this Emacs has the keyboard focus.
A frame whose `frame-focus-state' is `unknown' counts as not focused."
  (seq-some (lambda (frame) (eq (frame-focus-state frame) t)) (frame-list)))

(defun gm/bagatelle-notify--chat-shown-p (buffer)
  "Return non-nil when BUFFER is in a window of a visible frame.
The frame may be behind another app."
  (get-buffer-window buffer 'visible))

(defun gm/bagatelle-notify--finish-wanted-p (mode focused shown)
  "Return non-nil when a turn end notifies under MODE.
MODE is a value of `gm/bagatelle-notify-on-finish'.  FOCUSED says if
Emacs has the focus, SHOWN if the chat buffer is shown."
  (pcase mode
    ('background (not focused))
    ('hidden (not shown))
    ('always t)))

(defun gm/bagatelle-notify--finish-body ()
  "Return \"Finished\", with \": TITLE\" when the current chat has a title."
  (let ((title (or (bound-and-true-p eca-chat--custom-title)
                   (bound-and-true-p eca-chat--title))))
    (if (and (stringp title) (not (string-empty-p title)))
        (concat "Finished: " (substring-no-properties title))
      "Finished")))

(defun gm/bagatelle-notify--on-set-chat-loading (_session loading)
  "Note how the current chat's turn ends, from its new LOADING state.
Advice before ECA's `eca-chat--set-chat-loading': t starts a turn;
nil after `stopping' ends a turn you stopped."
  (condition-case nil
      (cond ((eq loading t)
             (setq gm/bagatelle-notify--turn-end nil))
            ((and (null loading)
                  (eq (bound-and-true-p eca-chat--chat-loading) 'stopping))
             (setq gm/bagatelle-notify--turn-end 'stopped)))
    (error nil)))

(defun gm/bagatelle-notify--on-finished ()
  "Notify that the current chat's turn ended.
`gm/bagatelle-notify-on-finish' says when.  For
`eca-chat-finished-hook', which runs in the chat buffer, whose
`default-directory' is the session's workspace folder.  Do nothing for
a turn you stopped, for a turn already notified, or when the chat is
busy again (a queued prompt started)."
  (condition-case nil
      (let ((state gm/bagatelle-notify--turn-end))
        (when (eq state 'stopped)
          (setq gm/bagatelle-notify--turn-end nil))
        (when (and (null state)
                   (not (and (fboundp 'eca-chat-status)
                             (memq (eca-chat-status (current-buffer)) '(running stopping))))
                   (gm/bagatelle-notify--finish-wanted-p
                    gm/bagatelle-notify-on-finish
                    (gm/bagatelle-notify--emacs-focused-p)
                    (gm/bagatelle-notify--chat-shown-p (current-buffer))))
          ;; Only ECA's turn start sets it back to nil: without that
          ;; function, keep notifying every turn end.
          (when (fboundp 'eca-chat--set-chat-loading)
            (setq gm/bagatelle-notify--turn-end 'notified))
          (gm/bagatelle-notify--send nil
                                     (gm/bagatelle-notify--workspace-name default-directory)
                                     (gm/bagatelle-notify--finish-body))))
    (error nil)))

(with-eval-after-load 'eca-chat
  (add-hook 'eca-chat-tool-call-functions #'gm/bagatelle-notify--on-tool-call)
  (add-hook 'eca-chat-finished-hook #'gm/bagatelle-notify--on-finished)
  (advice-add 'eca-chat--set-chat-loading :before #'gm/bagatelle-notify--on-set-chat-loading)
  (advice-add 'eca-chat-handle-ask-question :after #'gm/bagatelle-notify--on-ask-question))

(provide 'bagatelle--eca-herdr-beads-notify)
;;; bagatelle--eca-herdr-beads-notify.el ends here
