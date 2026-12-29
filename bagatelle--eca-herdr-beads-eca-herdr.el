;;; bagatelle--eca-herdr-beads-eca-herdr.el --- ECA chats as herdr-core terminals  -*- lexical-binding: t -*-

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

;; Makes ECA chats addressable as herdr-core terminals, so agents in
;; ECA can run, talk to, wait on and read each other with herdr's `hc'.
;;
;; This is the bridge of the first design: an `hc' shim (skills/eca-herdr/hc in the skills repo)
;; looks a terminal name up in this file's registry and serves the verb
;; through `emacsclient -e'.  The shim still calls the old `eca-herdr-'
;; names, so it no longer works with this file; the goatbetween design
;; (an ECA chat gets a tab in herdr-core, run by the goatbetween
;; program, see goatbetween/) replaces both.
;;
;; The goatbetween calls `gm/bagatelle-eca-herdr-goatbetween-attach'
;; once, to find or create its chat, then
;; `gm/bagatelle-eca-herdr-goatbetween-status' about once a second, and
;; `gm/bagatelle-eca-herdr-goatbetween-submit' for each text `hc send'
;; types into its tab.  Esc or Ctrl-C in the tab (`hc interrupt')
;; calls `gm/bagatelle-eca-herdr-goatbetween-stop', and a hangup
;; (`hc kill') calls `gm/bagatelle-eca-herdr-goatbetween-close'.
;; These return base64 JSON instead of writing a result file.  The
;; chat's own `hc' commands go out as its goatbetween tab through the
;; ECA module in eca-module/, not through this file.
;;
;; Ownership: this file owns the registry file
;; (~/.cache/eca-herdr/registry.json); the shim only reads it.  Every
;; entry point writes its JSON result to a file named by its last
;; argument, because emacsclient prints eval results readably and would
;; double-encode a string.
;;
;; Chat lifecycle: `gm/bagatelle-eca-herdr-spawn' creates the chat,
;; registers it and sends the first prompt before returning.  Every
;; submit bumps `turns-expected' and `eca-chat-finished-hook' bumps
;; `turns-done'.  Killing the buffer marks the terminal finished.
;;
;; ECA is not required at load time: the entry points load it.

;;; Code:

(require 'cl-lib)
(require 'json)
(require 'seq)
(require 'subr-x)

(defgroup gm/bagatelle-eca-herdr nil
  "ECA chats as herdr-core terminals."
  :group 'tools
  :prefix "gm/bagatelle-eca-herdr-")

(defcustom gm/bagatelle-eca-herdr-registry-dir
  (expand-file-name "~/.cache/eca-herdr/")
  "Where the bridge keeps its registry; the hc shim reads the same place."
  :type 'directory)

(defcustom gm/bagatelle-eca-herdr-display-chats nil
  "Whether spawning a chat for a herdr terminal shows a window.
When nil, spawned chats open without one."
  :type 'boolean)

(defcustom gm/bagatelle-eca-herdr-open-timeout 10
  "How many seconds to wait for ECA's server to list or open a saved chat.
Reopening a chat whose buffer is closed asks the server, while the
goatbetween waits in emacsclient: past this, the attach fails with an
error instead of leaving Emacs waiting."
  :type 'number)

(defvar-local gm/bagatelle-eca-herdr--name nil
  "The herdr terminal name of this chat buffer, when it is bridged.")

(defvar-local gm/bagatelle-eca-herdr--turns 0
  "How many turns this chat finished since a goatbetween attached to it.")

;; These are ECA's; the ones whose names have a double hyphen are
;; internal to ECA.
(defvar eca--sessions)
(defvar eca-chat--id)
(defvar eca-chat--chat-loading)
(defvar eca-chat--pending-questions)
(defvar eca-chat-finished-hook)
(declare-function eca-session "eca-util" ())
(declare-function eca-vals "eca-util" (map))
(declare-function eca--session-workspace-folders "eca-util" (session))
(declare-function eca-chat-title "eca-chat" ())
(declare-function eca-chat--new-chat "eca-chat" (session))
(declare-function eca-chat--get-last-buffer "eca-chat" (session))
(declare-function eca-chat--send-prompt "eca-chat" (session prompt))
(declare-function eca-chat--queue-prompt "eca-chat" (prompt))
(declare-function eca-chat--stop-prompt "eca-chat" (session))
(declare-function eca-chat--older-content-start "eca-chat" ())
(declare-function eca-chat--read-only-end-point "eca-chat" ())
(declare-function eca-chat--needs-attention-p "eca-chat" (buffer))
(declare-function eca-chat-buffers "eca-chat" (session))
(declare-function eca-chat-status "eca-chat" (buffer))
(declare-function eca-chat--invalidate-tab-line-cache "eca-chat" (&optional session))
(declare-function eca-chat--notify-status-changed "eca-chat" (session))
(defvar eca-chat--custom-title)
(defvar eca-api-response-timeout)
(declare-function eca-api-request-sync "eca-api" (session &rest args))
(declare-function eca-chat--begin-opening "eca-chat" (session chat-id))
(declare-function eca-chat--finish-opening "eca-chat" (session chat-id))
(declare-function eca-chat--handle-open-response "eca-chat"
                  (session from-buffer chat-id response))
(declare-function eca-chat-open "eca-chat" (session))

(defun gm/bagatelle-eca-herdr--require-eca ()
  "Load ECA's chat, or signal an error saying it is missing."
  (unless (require 'eca-chat nil t)
    (error "ECA is not installed")))

;;;; Registry

(defun gm/bagatelle-eca-herdr--registry-file ()
  "Return the registry file's name."
  (expand-file-name "registry.json" gm/bagatelle-eca-herdr-registry-dir))

(defun gm/bagatelle-eca-herdr--now-ms ()
  "Return the time now in milliseconds since the epoch."
  (round (* 1000 (float-time))))

(defun gm/bagatelle-eca-herdr--read-file (path)
  "Return the contents of the file PATH."
  (with-temp-buffer
    (insert-file-contents path)
    (buffer-substring-no-properties (point-min) (point-max))))

(defun gm/bagatelle-eca-herdr--write-json (path obj)
  "Write OBJ as JSON to PATH, replacing it in one step."
  (make-directory (file-name-directory (expand-file-name path)) t)
  (let ((temp (make-temp-file "eca-herdr-" nil ".json" (json-encode obj))))
    (rename-file temp (expand-file-name path) t)))

(defun gm/bagatelle-eca-herdr--normalize-entry (alist)
  "Return the registry entry ALIST, read from JSON, as a plist.
ALIST has string keys; the plist has keyword keys."
  (mapcan (lambda (pair) (list (intern (concat ":" (car pair))) (cdr pair)))
          alist))

(defun gm/bagatelle-eca-herdr--registry-read ()
  "Return the registry as an alist of (NAME . ENTRY-PLIST); nil when absent."
  (let ((json-key-type 'string)
        (json-object-type 'alist)
        (json-array-type 'list))
    (condition-case nil
        (mapcar (lambda (pair)
                  (cons (car pair)
                        (gm/bagatelle-eca-herdr--normalize-entry (cdr pair))))
                (cdr (assoc "terminals"
                            (json-read-file
                             (gm/bagatelle-eca-herdr--registry-file)))))
      (file-error nil))))

(defun gm/bagatelle-eca-herdr--registry-write (terminals)
  "Write TERMINALS, an alist of (NAME . ENTRY-PLIST), as the registry."
  (gm/bagatelle-eca-herdr--write-json
   (gm/bagatelle-eca-herdr--registry-file)
   `((version . 1) (terminals . ,terminals))))

(defun gm/bagatelle-eca-herdr--entry (name)
  "Return the registry entry of terminal NAME, or nil."
  (cdr (assoc name (gm/bagatelle-eca-herdr--registry-read))))

(defun gm/bagatelle-eca-herdr--update-entry (name update)
  "Replace NAME's registry entry with what UPDATE returns for it.
A nil result drops the entry.  Return the new entry."
  (let* ((terminals (gm/bagatelle-eca-herdr--registry-read))
         (entry (cdr (assoc name terminals)))
         (new (and entry (funcall update (copy-tree entry)))))
    (gm/bagatelle-eca-herdr--registry-write
     (delq nil
           (mapcar (lambda (pair)
                     (cond ((not (string= (car pair) name)) pair)
                           (new (cons name new))))
                   terminals)))
    new))

(defun gm/bagatelle-eca-herdr--check-name (name)
  "Return NAME when it is a valid terminal name, else signal an error."
  (unless (and (stringp name)
               (string-match-p "\\`[a-z0-9_-]\\{1,32\\}\\'" name))
    (error "Invalid terminal name %S: 1-32 of a-z 0-9 - _" name))
  name)

(defun gm/bagatelle-eca-herdr--dir-holds-p (folder cwd)
  "Return non-nil when FOLDER is CWD or one of its parents."
  (string-prefix-p (directory-file-name (expand-file-name folder))
                   (directory-file-name (expand-file-name cwd))))

(defun gm/bagatelle-eca-herdr--session-for (cwd)
  "Return the ECA session whose workspace holds CWD, else any running one.
Signal an error when no ECA session runs."
  (let ((sessions (or (eca-vals eca--sessions)
                      (error "No running ECA session"))))
    (or (seq-find (lambda (session)
                    (seq-some (lambda (folder)
                                (gm/bagatelle-eca-herdr--dir-holds-p folder cwd))
                              (eca--session-workspace-folders session)))
                  sessions)
        (car sessions))))

(defun gm/bagatelle-eca-herdr--sessions-for (cwd)
  "Return the running ECA sessions, those whose workspace holds CWD first."
  (let ((sessions (eca-vals eca--sessions)))
    (cl-stable-sort (copy-sequence sessions) #'>
                    :key (lambda (session)
                           (if (seq-some (lambda (folder)
                                           (gm/bagatelle-eca-herdr--dir-holds-p folder cwd))
                                         (eca--session-workspace-folders session))
                               1 0)))))

(defun gm/bagatelle-eca-herdr--open-chat (session)
  "Open a new chat in ECA SESSION and return its buffer.
Show it only when `gm/bagatelle-eca-herdr-display-chats' is non-nil."
  (let ((display-buffer-overriding-action
         (unless gm/bagatelle-eca-herdr-display-chats
           '(display-buffer-no-window (allow-no-window . t)))))
    (eca-chat--new-chat session))
  (let ((buffer (eca-chat--get-last-buffer session)))
    (unless (buffer-live-p buffer)
      (error "The new chat buffer did not open"))
    buffer))

;;;; Result plumbing

(defmacro gm/bagatelle-eca-herdr--with-result (out-file &rest body)
  "Run BODY and write what it returns, or its error, as JSON to OUT-FILE.
Return nil.  Every entry point wraps itself in this: emacsclient -e
prints eval results readably, which would double-encode a string."
  (declare (indent 1) (debug t))
  `(let ((result
          (condition-case err
              (progn ,@body)
            (error (list :error (list :kind "error"
                                      :message (error-message-string err)))))))
     (gm/bagatelle-eca-herdr--write-json ,out-file result)
     nil))

(defun gm/bagatelle-eca-herdr--attach-buffer (name buffer template cwd)
  "Register BUFFER as herdr terminal NAME and install the bridge hooks.
TEMPLATE and CWD go into the registry entry.  Return NAME."
  (with-current-buffer buffer
    (setq-local gm/bagatelle-eca-herdr--name name)
    (add-hook 'kill-buffer-hook #'gm/bagatelle-eca-herdr--on-buffer-killed nil t)
    (add-hook 'eca-chat-finished-hook #'gm/bagatelle-eca-herdr--on-chat-finished nil t)
    (gm/bagatelle-eca-herdr--registry-write
     (cons (cons name
                 (list :chat-id eca-chat--id
                       :buffer (buffer-name)
                       :template template
                       :title (eca-chat-title)
                       :cwd cwd
                       :state "live"
                       :turns-expected (if eca-chat--chat-loading 1 0)
                       :turns-done 0
                       :created-ms (gm/bagatelle-eca-herdr--now-ms)
                       :finished-ms nil))
           (gm/bagatelle-eca-herdr--registry-read)))
    name))

(defun gm/bagatelle-eca-herdr--live-buffer (name)
  "Return the live chat buffer of terminal NAME, or signal why there is none."
  (let* ((entry (or (gm/bagatelle-eca-herdr--entry name)
                    (error "No terminal %s" name)))
         (buffer (get-buffer (plist-get entry :buffer))))
    (unless (buffer-live-p buffer)
      (error "Terminal %s has no live chat buffer" name))
    buffer))

(defun gm/bagatelle-eca-herdr--submit-text (buffer text)
  "Send TEXT as the next prompt of chat BUFFER; return non-nil if queued.
While the chat is busy, ECA queues the text and sends it when the
turn ends; texts queued together go out as one prompt."
  (with-current-buffer buffer
    (let ((queued (and eca-chat--chat-loading t)))
      (if queued
          (eca-chat--queue-prompt text)
        (eca-chat--send-prompt (eca-session) text))
      queued)))

;;;; Entry points (called through emacsclient)

;;;###autoload
(defun gm/bagatelle-eca-herdr-spawn (name task-file cwd template out-file)
  "Create a chat for herdr terminal NAME and send it TASK-FILE's text.
The chat goes in the ECA session whose workspace holds CWD, else in
any running session; TEMPLATE
is recorded.  Registration completes before this returns.  OUT-FILE
receives the JSON result."
  (gm/bagatelle-eca-herdr--with-result out-file
    (gm/bagatelle-eca-herdr--require-eca)
    (gm/bagatelle-eca-herdr--check-name name)
    (when (gm/bagatelle-eca-herdr--entry name)
      (error "Terminal %s exists already" name))
    (let ((session (gm/bagatelle-eca-herdr--session-for cwd))
          (text (gm/bagatelle-eca-herdr--read-file task-file)))
      (let ((buffer (gm/bagatelle-eca-herdr--open-chat session)))
        (with-current-buffer buffer
          (eca-chat--send-prompt session text))
        (let ((chat-id (with-current-buffer buffer eca-chat--id)))
          (gm/bagatelle-eca-herdr--attach-buffer name buffer template cwd)
          (list :ok t :chat-id chat-id
                :buffer (buffer-name buffer)
                :title (with-current-buffer buffer (eca-chat-title))))))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-submit (name send-file out-file)
  "Submit SEND-FILE's text as terminal NAME's next prompt.
While the chat is busy the text is queued; it goes out when the turn
ends.  OUT-FILE receives the JSON result."
  (gm/bagatelle-eca-herdr--with-result out-file
    (gm/bagatelle-eca-herdr--require-eca)
    (let ((text (gm/bagatelle-eca-herdr--read-file send-file))
          (buffer (gm/bagatelle-eca-herdr--live-buffer name)))
      (let ((queued (gm/bagatelle-eca-herdr--submit-text buffer text)))
        (gm/bagatelle-eca-herdr--update-entry
         name (lambda (entry)
                (plist-put entry :turns-expected
                           (1+ (plist-get entry :turns-expected)))))
        (list :ok t :queued queued)))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-read (name lines out-file)
  "Write the last LINES lines of terminal NAME's chat history to OUT-FILE.
LINES is a string, as emacsclient passes it."
  (gm/bagatelle-eca-herdr--with-result out-file
    (gm/bagatelle-eca-herdr--require-eca)
    (let ((buffer (gm/bagatelle-eca-herdr--live-buffer name))
          (count (string-to-number lines)))
      (with-current-buffer buffer
        (let* ((text (buffer-substring-no-properties
                      (eca-chat--older-content-start)
                      (eca-chat--read-only-end-point)))
               (all-lines (split-string text "\n"))
               (all-lines
                (if (and all-lines (string-empty-p (car (last all-lines))))
                    (nbutlast all-lines)
                  all-lines)))
          (list :ok t :text (string-join (last all-lines (max 1 count))
                                         "\n")))))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-status (name out-file)
  "Write terminal NAME's live status to OUT-FILE."
  (gm/bagatelle-eca-herdr--with-result out-file
    (let* ((entry (gm/bagatelle-eca-herdr--entry name))
           (buffer (and entry (get-buffer (plist-get entry :buffer)))))
      (if (buffer-live-p buffer)
          (progn
            (gm/bagatelle-eca-herdr--require-eca)
            (with-current-buffer buffer
              (list :live t
                    :loading (and eca-chat--chat-loading t)
                    :attention (and (eca-chat--needs-attention-p buffer) t)
                    :title (eca-chat-title))))
        (list :live nil)))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-close (name out-file)
  "Kill terminal NAME's chat buffer; the terminal becomes finished.
OUT-FILE receives the JSON result."
  (gm/bagatelle-eca-herdr--with-result out-file
    (let ((buffer (gm/bagatelle-eca-herdr--live-buffer name)))
      ;; Count as a user kill so eca-chat drops the chat like C-c C-k would.
      (let ((this-command #'gm/bagatelle-eca-herdr-close))
        (kill-buffer buffer))
      (list :ok t :closed t))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-rm (name out-file)
  "Forget terminal NAME: drop its registry entry.
The chat on the ECA server is untouched.  OUT-FILE receives the JSON
result."
  (gm/bagatelle-eca-herdr--with-result out-file
    (unless (gm/bagatelle-eca-herdr--entry name)
      (error "No terminal %s" name))
    (gm/bagatelle-eca-herdr--update-entry name #'ignore)
    (list :ok t :removed name)))

;;;; Goatbetween entry points (called by the goatbetween program)

;; The goatbetween (goatbetween/ in this repo) is the herdr-core tab of
;; an ECA chat.  It calls these through emacsclient about once a second.
;; Each returns its JSON result base64-encoded: emacsclient prints the
;; string readably, and base64 survives that untouched.

(defun gm/bagatelle-eca-herdr--b64-json (obj)
  "Return OBJ as JSON, UTF-8 encoded then base64-encoded on one line."
  (base64-encode-string (encode-coding-string (json-encode obj) 'utf-8) t))

(defmacro gm/bagatelle-eca-herdr--b64-result (&rest body)
  "Run BODY and return what it returns, or its error, as base64 JSON.
An error becomes the object {\"error\": MESSAGE}."
  (declare (indent 0) (debug t))
  `(gm/bagatelle-eca-herdr--b64-json
    (condition-case err
        (progn ,@body)
      (error (list :error (error-message-string err))))))

(defun gm/bagatelle-eca-herdr--chat-buffers ()
  "Return the live chat buffers of every ECA session."
  (mapcan (lambda (session) (copy-sequence (eca-chat-buffers session)))
          (eca-vals eca--sessions)))

(defun gm/bagatelle-eca-herdr--chat-title (buffer)
  "Return the title of chat BUFFER, without text properties."
  (with-current-buffer buffer
    (substring-no-properties (eca-chat-title))))

(defun gm/bagatelle-eca-herdr--chat-by-id (chat-id)
  "Return the live chat buffer whose id is CHAT-ID, or nil."
  (seq-find (lambda (buffer)
              (equal (buffer-local-value 'eca-chat--id buffer) chat-id))
            (gm/bagatelle-eca-herdr--chat-buffers)))

(defun gm/bagatelle-eca-herdr--new-chat (title cwd)
  "Create a chat titled TITLE and return its buffer.
It goes in the ECA session whose workspace holds CWD, else in any
running session.  With TITLE nil, ECA titles the chat itself."
  (let ((session (gm/bagatelle-eca-herdr--session-for cwd)))
    (with-current-buffer (gm/bagatelle-eca-herdr--open-chat session)
      (when title
        (setq-local eca-chat--custom-title title)
        ;; As `eca-chat-rename' does, so that ECA's tab line and
        ;; eca-workspaces show the title.  Both are private to ECA.
        (when (fboundp 'eca-chat--invalidate-tab-line-cache)
          (eca-chat--invalidate-tab-line-cache session))
        (when (fboundp 'eca-chat--notify-status-changed)
          (eca-chat--notify-status-changed session)))
      (current-buffer))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-chats-in (directory)
  "Return the live ECA chats of the sessions whose workspace holds DIRECTORY.
Each is a list of its id, its title and the time its buffer was last
shown (else now), newest first: the shape herdr.el's harness
`:sessions' function answers, so that resuming the goatbetween harness
offers them.  Answer nil when ECA is not loaded or runs no session."
  (when (bound-and-true-p eca--sessions)
    (let ((chats
           (mapcan
            (lambda (session)
              (when (seq-some (lambda (folder)
                                (gm/bagatelle-eca-herdr--dir-holds-p folder directory))
                              (eca--session-workspace-folders session))
                (mapcar (lambda (buffer)
                          (list (buffer-local-value 'eca-chat--id buffer)
                                (gm/bagatelle-eca-herdr--chat-title buffer)
                                (or (buffer-local-value 'buffer-display-time buffer)
                                    (current-time))))
                        (seq-filter #'buffer-live-p (eca-chat-buffers session)))))
            (eca-vals eca--sessions))))
      (sort chats (lambda (a b) (time-less-p (nth 2 b) (nth 2 a)))))))

(defun gm/bagatelle-eca-herdr--count-turn (&rest _)
  "Count one finished turn of this chat, for its goatbetween."
  (cl-incf gm/bagatelle-eca-herdr--turns))

(defun gm/bagatelle-eca-herdr--id-p (chat)
  "Return non-nil when CHAT looks like an ECA chat id, a UUID."
  (let ((case-fold-search t))
    (string-match-p
     "\\`[0-9a-f]\\{8\\}\\(?:-[0-9a-f]\\{4\\}\\)\\{3\\}-[0-9a-f]\\{12\\}\\'"
     chat)))

(defun gm/bagatelle-eca-herdr--server-request (session method params)
  "Send METHOD with PARAMS to ECA SESSION's server; return its answer.
Wait at most `gm/bagatelle-eca-herdr-open-timeout' seconds; signal
an error naming METHOD when the server fails or does not answer."
  (let ((eca-api-response-timeout gm/bagatelle-eca-herdr-open-timeout))
    (condition-case err
        (eca-api-request-sync session :method method :params params)
      (error
       (error "The ECA server failed %s (waiting at most %ss): %s"
              method gm/bagatelle-eca-herdr-open-timeout
              (error-message-string err))))))

(defun gm/bagatelle-eca-herdr--saved-chat-session (chat-id cwd)
  "Return the ECA session whose server keeps the chat CHAT-ID, or nil.
Ask the sessions whose workspace holds CWD first, then the others."
  (seq-find (lambda (session)
              (seq-some (lambda (saved) (equal (plist-get saved :id) chat-id))
                        (plist-get (gm/bagatelle-eca-herdr--server-request
                                    session "chat/list" nil)
                                   :chats)))
            (gm/bagatelle-eca-herdr--sessions-for cwd)))

(defun gm/bagatelle-eca-herdr--reopen-chat (session chat-id)
  "Reopen the saved chat CHAT-ID of ECA SESSION; return its new buffer.
This is what `eca-chat-resume' does once a chat is picked, but it
waits for the server's answer, at most
`gm/bagatelle-eca-herdr-open-timeout' seconds, and shows the chat only
when `gm/bagatelle-eca-herdr-display-chats' is non-nil.  The server
sends the chat's history before its answer."
  (eca-chat--begin-opening session chat-id)
  (let ((response
         (unwind-protect
             (gm/bagatelle-eca-herdr--server-request
              session "chat/open"
              (append (list :chatId chat-id)
                      (when (bound-and-true-p eca-chat-history-page-size)
                        (list :limit eca-chat-history-page-size))))
           (eca-chat--finish-opening session chat-id)))
        (show (symbol-function 'eca-chat-open)))
    (cl-letf (((symbol-function 'eca-chat-open)
               (lambda (session)
                 (when gm/bagatelle-eca-herdr-display-chats
                   (funcall show session)))))
      (eca-chat--handle-open-response session nil chat-id response))))

(defun gm/bagatelle-eca-herdr--find-or-create-chat (chat cwd)
  "Return the buffer of the chat whose id or title is CHAT.
Look in the live chat buffers first.  When CHAT is a chat id (a
UUID) that none of them has, reopen that chat from ECA's server,
asking first the session whose workspace holds CWD; signal an error
when no server keeps it.  When CHAT is a title that no live chat
has, create a chat titled CHAT in the session whose workspace holds
CWD.  Signal an error when several chats have the title CHAT."
  (or (gm/bagatelle-eca-herdr--chat-by-id chat)
      (let ((matches (seq-filter
                      (lambda (buffer)
                        (equal (gm/bagatelle-eca-herdr--chat-title buffer) chat))
                      (gm/bagatelle-eca-herdr--chat-buffers))))
        (when (cdr matches)
          (error "%d chats are titled %S: %s; name one by its id"
                 (length matches) chat
                 (mapconcat (lambda (buffer)
                              (buffer-local-value 'eca-chat--id buffer))
                            matches ", ")))
        (car matches))
      (if (gm/bagatelle-eca-herdr--id-p chat)
          (let ((session (or (gm/bagatelle-eca-herdr--saved-chat-session chat cwd)
                             (error "No live or saved ECA chat has the id %s" chat))))
            (gm/bagatelle-eca-herdr--reopen-chat session chat))
        (gm/bagatelle-eca-herdr--new-chat chat cwd))))

(defun gm/bagatelle-eca-herdr--attached (buffer)
  "Count the finished turns of chat BUFFER from now on; return its id, as a plist."
  (with-current-buffer buffer
    (add-hook 'eca-chat-finished-hook #'gm/bagatelle-eca-herdr--count-turn nil t))
  (list :chat_id (buffer-local-value 'eca-chat--id buffer)))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-attach (chat cwd)
  "Find the chat whose id or title is CHAT, or create it; return its id.
A chat id whose buffer is closed is reopened from ECA's server; an
id no live or saved chat has is an error.  A new chat goes in the
ECA session whose workspace holds CWD, else in any running session,
and gets CHAT as its title.  Return base64 JSON: {\"chat_id\"}, or
{\"error\"}."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (gm/bagatelle-eca-herdr--attached
     (gm/bagatelle-eca-herdr--find-or-create-chat chat cwd))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-create (cwd)
  "Create a new chat, untitled, and return its id.
It goes in the ECA session whose workspace holds CWD, else in any
running session; ECA titles it from its first prompt.  This is the
chat of a goatbetween started with --new, as the subagent-eca
template does.  Return base64 JSON: {\"chat_id\"}, or {\"error\"}."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (gm/bagatelle-eca-herdr--attached
     (gm/bagatelle-eca-herdr--new-chat nil cwd))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-status (chat-id)
  "Return the state of the chat whose id is CHAT-ID, as base64 JSON.
The object is {\"live\": false} once the chat buffer is gone, else
{\"live\": true, \"title\", \"status\", \"turns\"}, status being the
name of what `eca-chat-status' returns (idle, running, stopping,
waiting-approval or waiting-answer) and turns how many turns the chat
finished since the goatbetween attached."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (if-let* ((buffer (gm/bagatelle-eca-herdr--chat-by-id chat-id)))
        (list :live t
              :title (gm/bagatelle-eca-herdr--chat-title buffer)
              :status (symbol-name (eca-chat-status buffer))
              :turns (buffer-local-value 'gm/bagatelle-eca-herdr--turns buffer))
      (list :live json-false))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-submit (chat-id text)
  "Send TEXT as the next prompt of the chat whose id is CHAT-ID.
TEXT is UTF-8 then base64, so any text survives emacsclient's
command line; it goes to the chat unchanged.  While the chat is busy
ECA queues it.  Return base64 JSON: {\"queued\"}, or {\"error\"}."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (let ((buffer (or (gm/bagatelle-eca-herdr--chat-by-id chat-id)
                      (error "No live chat %s" chat-id)))
          (text (decode-coding-string (base64-decode-string text) 'utf-8)))
      (list :queued (if (gm/bagatelle-eca-herdr--submit-text buffer text)
                        t
                      json-false)))))

(defun gm/bagatelle-eca-herdr--stop-turn (buffer)
  "Stop the running turn of chat BUFFER, as `eca-chat-stop-prompt' does.
Return non-nil when there was a turn to stop: ECA stops a turn that
is loading or waits on questions, and cancels those questions."
  (with-current-buffer buffer
    (when (or (eq eca-chat--chat-loading t) eca-chat--pending-questions)
      (eca-chat--stop-prompt (eca-session))
      t)))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-stop (chat-id)
  "Stop the running turn of the chat whose id is CHAT-ID.
This is what Esc or Ctrl-C in the chat's goatbetween tab does, so
`hc interrupt' on the tab stops the chat.  Return base64 JSON:
{\"stopped\"}, false when the chat had no turn running, or {\"error\"}."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (let ((buffer (or (gm/bagatelle-eca-herdr--chat-by-id chat-id)
                      (error "No live chat %s" chat-id))))
      (list :stopped (if (gm/bagatelle-eca-herdr--stop-turn buffer) t json-false)))))

;;;###autoload
(defun gm/bagatelle-eca-herdr-goatbetween-close (chat-id)
  "Stop the chat whose id is CHAT-ID and kill its buffer.
This is what `hc kill' on the chat's goatbetween tab does.  The
chat is not deleted: as when a person kills a chat buffer, ECA
keeps it on the server, where it can be resumed.  Return base64
JSON: {\"closed\"}, false when the chat was gone already, or
{\"error\"}."
  (gm/bagatelle-eca-herdr--b64-result
    (gm/bagatelle-eca-herdr--require-eca)
    (let ((buffer (gm/bagatelle-eca-herdr--chat-by-id chat-id)))
      (when buffer
        ;; A stop that fails (ECA's server gone, say) must not keep
        ;; the buffer alive: the tab is ending either way.
        (with-demoted-errors "eca-herdr: stop before close: %S"
          (gm/bagatelle-eca-herdr--stop-turn buffer))
        ;; ECA's kill hook tidies the session (drops the chat, moves
        ;; windows to a sibling chat) only for a kill a person asked
        ;; for, which it tells by `this-command'.  No query may stop
        ;; it: one would wait in the daemon's minibuffer, unseen.
        (let ((this-command #'kill-buffer)
              (kill-buffer-query-functions nil))
          (kill-buffer buffer)))
      (list :closed (if buffer t json-false)))))

;;;; Hooks

(defun gm/bagatelle-eca-herdr--on-buffer-killed ()
  "Mark this buffer's terminal finished in the registry."
  (when gm/bagatelle-eca-herdr--name
    (ignore-errors
      (gm/bagatelle-eca-herdr--update-entry
       gm/bagatelle-eca-herdr--name
       (lambda (entry)
         (plist-put (plist-put entry :state "finished")
                    :finished-ms (gm/bagatelle-eca-herdr--now-ms)))))))

(defun gm/bagatelle-eca-herdr--on-chat-finished (&rest _)
  "Count one finished turn for this buffer's terminal."
  (when gm/bagatelle-eca-herdr--name
    (ignore-errors
      (gm/bagatelle-eca-herdr--update-entry
       gm/bagatelle-eca-herdr--name
       (lambda (entry)
         (plist-put entry :turns-done
                    (1+ (plist-get entry :turns-done))))))))

;;;; Commands

;;;###autoload
(defun gm/bagatelle-eca-herdr-attach-current-chat (&optional name)
  "Bridge the current ECA chat buffer as herdr terminal NAME.
The hc verbs (read, send, wait, get) can then address a chat you
opened yourself."
  (interactive)
  (unless (derived-mode-p 'eca-chat-mode)
    (user-error "Not in an ECA chat buffer"))
  (when gm/bagatelle-eca-herdr--name
    (user-error "This chat is already terminal %s" gm/bagatelle-eca-herdr--name))
  (let* ((default (format "eca-%s" eca-chat--id))
         (name (or name (read-string
                         (format "herdr terminal name (default %s): " default)
                         nil nil default))))
    (gm/bagatelle-eca-herdr--check-name name)
    (when (gm/bagatelle-eca-herdr--entry name)
      (user-error "Terminal %s exists already" name))
    (gm/bagatelle-eca-herdr--attach-buffer
     name (current-buffer) nil (directory-file-name default-directory))
    (message "ECA chat bridged as terminal %s" name)))

;;;###autoload
(defun gm/bagatelle-eca-herdr-detach-current-chat ()
  "Unbridge the current chat buffer from its herdr terminal."
  (interactive)
  (unless gm/bagatelle-eca-herdr--name
    (user-error "This chat is not bridged"))
  (remove-hook 'kill-buffer-hook #'gm/bagatelle-eca-herdr--on-buffer-killed t)
  (remove-hook 'eca-chat-finished-hook #'gm/bagatelle-eca-herdr--on-chat-finished t)
  (gm/bagatelle-eca-herdr--update-entry gm/bagatelle-eca-herdr--name #'ignore)
  (message "ECA chat detached from terminal %s" gm/bagatelle-eca-herdr--name)
  (kill-local-variable 'gm/bagatelle-eca-herdr--name))

(provide 'bagatelle--eca-herdr-beads-eca-herdr)
;;; bagatelle--eca-herdr-beads-eca-herdr.el ends here
