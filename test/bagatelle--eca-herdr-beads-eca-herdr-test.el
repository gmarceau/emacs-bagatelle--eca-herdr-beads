;;; bagatelle--eca-herdr-beads-eca-herdr-test.el --- Unit tests for the goatbetween's Emacs side  -*- lexical-binding: t -*-

;; Copyright (C) 2026 Guillaume Marceau
;; SPDX-License-Identifier: GPL-3.0-or-later

;;; Commentary:

;; Layer 1 for bagatelle--eca-herdr-beads-eca-herdr.el: ECA is never
;; loaded.  Run from the repo root with `task test'.

;;; Code:

(require 'ert)
(require 'json)
(require 'cl-lib)
(add-to-list 'load-path
             (expand-file-name ".." (file-name-directory (or load-file-name buffer-file-name))))
(require 'bagatelle--eca-herdr-beads-eca-herdr)

;;;; Goatbetween entry points

(defun gm/bagatelle-eca-herdr-test-decode (b64)
  "Return the base64 JSON B64 as an alist with symbol keys."
  (let ((json-object-type 'alist) (json-array-type 'list))
    (json-read-from-string
     (decode-coding-string (base64-decode-string b64) 'utf-8))))

(defvar eca--sessions)

(defvar-local gm/bagatelle-eca-herdr-test--status nil
  "The status a fake chat buffer has, in the goatbetween tests.")

(defmacro gm/bagatelle-eca-herdr-test-with-chats (specs &rest body)
  "Run BODY with fake chat buffers, one per (ID TITLE STATUS) in SPECS.
ECA is stubbed: `eca-chat-title' and `eca-chat-status' read the
buffer-local variables the fake buffers get (an untitled chat is
\"Empty chat\", as in ECA).  The new chats that
`eca-chat--new-chat' would make are pushed to `created' (bound in BODY)."
  (declare (indent 1) (debug t))
  `(let* ((buffers (mapcar (lambda (spec)
                             (with-current-buffer (generate-new-buffer "fake-chat")
                               (setq-local eca-chat--id (nth 0 spec))
                               (setq-local eca-chat--chat-loading nil)
                               (setq-local eca-chat--custom-title (nth 1 spec))
                               (setq-local gm/bagatelle-eca-herdr-test--status (nth 2 spec))
                               (current-buffer)))
                           ,specs))
          (created nil))
     (unwind-protect
         (cl-letf (((symbol-function 'gm/bagatelle-eca-herdr--require-eca) #'ignore)
                   ((symbol-function 'eca-vals) #'identity)
                   ((symbol-function 'gm/bagatelle-eca-herdr--chat-buffers)
                    (lambda () (seq-filter #'buffer-live-p (append buffers created))))
                   ((symbol-function 'gm/bagatelle-eca-herdr--session-for)
                    (lambda (_cwd) 'session))
                   ((symbol-function 'eca-chat-title)
                    (lambda () (or (bound-and-true-p eca-chat--custom-title) "Empty chat")))
                   ((symbol-function 'eca-chat-status)
                    (lambda (buffer)
                      (buffer-local-value 'gm/bagatelle-eca-herdr-test--status buffer)))
                   ((symbol-function 'eca-chat--new-chat)
                    (lambda (_session)
                      (with-current-buffer (generate-new-buffer "new-chat")
                        (setq-local eca-chat--id "new-id")
                        (setq-local gm/bagatelle-eca-herdr-test--status 'idle)
                        (push (current-buffer) created))))
                   ((symbol-function 'eca-chat--get-last-buffer)
                    (lambda (_session) (car created))))
           (let ((eca--sessions nil))
             ,@body))
       (mapc #'kill-buffer (append buffers created)))))

(defconst gm/bagatelle-eca-herdr-test--pid (number-to-string (emacs-pid))
  "The pid of a goatbetween that runs: this Emacs's own.")

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/by-title-or-id ()
  ;; obligation: rule-success.AttachToOpenChat
  ;; obligation: rule-failure.AttachToNewChat.1
  ;; obligation: rule-failure.RefuseAmbiguousTitle.2
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle)
                                            ("c2" "Other" running))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-attach "Fix the tests" "/w" gm/bagatelle-eca-herdr-test--pid))
                   '((chat_id . "c1"))))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-attach "c2" "/w" gm/bagatelle-eca-herdr-test--pid))
                   '((chat_id . "c2"))))
    (should-not created)))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/an-untitled-chat-has-no-title ()
  ;; ECA shows "Empty chat" for an untitled chat: that title is not its own.
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" nil idle) ("c2" nil idle))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-attach "Empty chat" "/w" gm/bagatelle-eca-herdr-test--pid))
                   '((chat_id . "new-id"))))
    (should (= (length created) 1))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/creates-a-missing-chat ()
  ;; obligation: rule-success.CreateChatForNewTitle
  ;; obligation: when-set.CreateChatForNewTitle.HerdrTab.chat
  ;; obligation: entity-optional.Chat.title
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (let ((refreshed nil))
      (cl-letf (((symbol-function 'eca-chat--invalidate-tab-line-cache)
                 (lambda (&optional session) (push (list 'tab-line session) refreshed)))
                ((symbol-function 'eca-chat--notify-status-changed)
                 (lambda (session) (push (list 'status session) refreshed))))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-attach "Brand «new»" "/w" gm/bagatelle-eca-herdr-test--pid))
                       '((chat_id . "new-id")))))
      (should (equal (reverse refreshed) '((tab-line session) (status session)))))
    (should (= (length created) 1))
    (should (equal (alist-get 'title (gm/bagatelle-eca-herdr-test-decode
                                      (gm/bagatelle-eca-herdr-goatbetween-status "new-id")))
                   "Brand «new»"))
    ;; ECA's server is told the title once a turn has ended.
    (with-current-buffer (car created)
      (should (equal gm/bagatelle-eca-herdr--untold-title "Brand «new»"))
      (should (memq #'gm/bagatelle-eca-herdr--tell-title eca-chat-finished-hook)))))

(defmacro gm/bagatelle-eca-herdr-test-with-untold-title (&rest body)
  "Run BODY in a fake chat c1 whose given title ECA's server was not told.
`requests' (bound in BODY) collects each request, newest first, as a
list of its method, its params and its success callback."
  (declare (indent 0) (debug t))
  `(with-temp-buffer
     (setq-local eca-chat--id "c1")
     (setq-local eca-chat--custom-title "Given")
     (setq-local gm/bagatelle-eca-herdr--untold-title "Given")
     (add-hook 'eca-chat-finished-hook #'gm/bagatelle-eca-herdr--tell-title nil t)
     (let ((requests nil))
       (cl-letf (((symbol-function 'eca-session) (lambda () 'session))
                 ;; ECA runs the hook in its process filter: never wait there.
                 ((symbol-function 'eca-api-request-sync)
                  (lambda (&rest _) (ert-fail "Waited for the server")))
                 ((symbol-function 'eca-api-request-async)
                  (lambda (_session &rest args)
                    (push (list (plist-get args :method) (plist-get args :params)
                                (plist-get args :success-callback))
                          requests))))
         ,@body))))

(ert-deftest gm/bagatelle-eca-herdr--tell-title/again-until-the-server-answers ()
  (gm/bagatelle-eca-herdr-test-with-untold-title
    (run-hooks 'eca-chat-finished-hook)
    ;; No answer: the next turn's end tells it again.
    (run-hooks 'eca-chat-finished-hook)
    (should (equal (mapcar #'butlast requests)
                   (make-list 2 '("chat/update" (:chatId "c1" :title "Given")))))
    ;; The answer comes in whatever buffer is current then.
    (let ((answered (nth 2 (car requests))))
      (with-temp-buffer (funcall answered nil)))
    (should-not gm/bagatelle-eca-herdr--untold-title)
    (run-hooks 'eca-chat-finished-hook)
    (should (= (length requests) 2))))

(ert-deftest gm/bagatelle-eca-herdr--tell-title/not-after-a-rename ()
  (gm/bagatelle-eca-herdr-test-with-untold-title
    ;; As `eca-chat-rename' does.
    (setq-local eca-chat--custom-title nil)
    (run-hooks 'eca-chat-finished-hook)
    (should-not requests)
    (should-not (memq #'gm/bagatelle-eca-herdr--tell-title eca-chat-finished-hook))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/always-a-new-untitled-chat ()
  ;; obligation: rule-success.AttachToNewChat
  ;; obligation: entity-optional.Chat.title
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (let ((refreshed nil))
      (cl-letf (((symbol-function 'eca-chat--invalidate-tab-line-cache)
                 (lambda (&optional _session) (push 'tab-line refreshed))))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-create "/w" gm/bagatelle-eca-herdr-test--pid))
                       '((chat_id . "new-id")))))
      (should-not refreshed))
    (should (= (length created) 1))
    (with-current-buffer (car created)
      (should-not (bound-and-true-p eca-chat--custom-title))
      (should-not (memq #'gm/bagatelle-eca-herdr--tell-title eca-chat-finished-hook))
      (should (memq #'gm/bagatelle-eca-herdr--count-turn eca-chat-finished-hook)))))

;;;; A new chat's model and agent

(defmacro gm/bagatelle-eca-herdr-test-with-session-choices (&rest body)
  "Run BODY with the fake session offering models m1, m2 and agents code, plan.
Its defaults are m1 and code."
  (declare (indent 0) (debug t))
  `(cl-letf (((symbol-function 'eca--session-models) (lambda (_s) ["m1" "m2"]))
             ((symbol-function 'eca--session-chat-agents) (lambda (_s) ["code" "plan"]))
             ((symbol-function 'eca--session-chat-default-model) (lambda (_s) "m1"))
             ((symbol-function 'eca--session-chat-default-agent) (lambda (_s) "code")))
     ,@body))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/with-a-model-and-an-agent ()
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (gm/bagatelle-eca-herdr-test-with-session-choices
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-create
                       "/w" gm/bagatelle-eca-herdr-test--pid "m2" "plan"))
                     '((chat_id . "new-id"))))
      (with-current-buffer (car created)
        (should (equal eca-chat--selected-model "m2"))
        (should (equal eca-chat--selected-agent "plan"))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/empty-choices-keep-the-defaults ()
  ;; The session's lists are not even read: ECA picks its defaults.
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (gm/bagatelle-eca-herdr-goatbetween-create "/w" gm/bagatelle-eca-herdr-test--pid "" "")
    (with-current-buffer (car created)
      (should-not (local-variable-p 'eca-chat--selected-model))
      (should-not (local-variable-p 'eca-chat--selected-agent)))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/refuses-an-unknown-model-or-agent ()
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (gm/bagatelle-eca-herdr-test-with-session-choices
      (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                        (gm/bagatelle-eca-herdr-goatbetween-create
                                         "/w" gm/bagatelle-eca-herdr-test--pid "m9" "")))
                     "No ECA model m9; this session has: m1, m2"))
      (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                        (gm/bagatelle-eca-herdr-goatbetween-create
                                         "/w" gm/bagatelle-eca-herdr-test--pid "" "email")))
                     "No ECA agent email; this session has: code, plan"))
      (should-not created))))

;; Names of a long list, as ECA's hundreds of models: m00 ... m19, then two
;; that hold "glm".
(defconst gm/bagatelle-eca-herdr-test--many
  (append (mapcar (lambda (i) (format "m%02d" i)) (number-sequence 0 19))
          '("inco/glm-5.3-flash" "openrouter/z-ai/GLM-5.3")))

(ert-deftest gm/bagatelle-eca-herdr--close-to/a-short-list-whole ()
  (should (equal (gm/bagatelle-eca-herdr--close-to "x" '("code" "plan")) "code, plan")))

(ert-deftest gm/bagatelle-eca-herdr--close-to/the-names-holding-it-case-ignored ()
  (should (equal (gm/bagatelle-eca-herdr--close-to "glm" gm/bagatelle-eca-herdr-test--many)
                 "inco/glm-5.3-flash, openrouter/z-ai/GLM-5.3 (closest of 22)")))

(ert-deftest gm/bagatelle-eca-herdr--close-to/else-the-five-nearest ()
  (should (equal (gm/bagatelle-eca-herdr--close-to "m2x" gm/bagatelle-eca-herdr-test--many)
                 "m00, m01, m02, m03, m04 (closest of 22)"))
  (should (string-prefix-p "m19"
                           (gm/bagatelle-eca-herdr--close-to "n19" gm/bagatelle-eca-herdr-test--many))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-choices/the-session-lists-and-defaults ()
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (gm/bagatelle-eca-herdr-test-with-session-choices
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-choices "/w"))
                     '((models "m1" "m2") (agents "code" "plan")
                       (model . "m1") (agent . "code")))))))

;; A pid no process has: pids stay below 2^22 on Linux and macOS.
(defconst gm/bagatelle-eca-herdr-test--dead-pid "99999999"
  "The pid of a goatbetween that is gone.")

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/closes-the-chat-of-a-gone-goatbetween ()
  ;; obligation: rule-success.KillBeforeAttach
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (should (equal (alist-get 'error
                              (gm/bagatelle-eca-herdr-test-decode
                               (gm/bagatelle-eca-herdr-goatbetween-create
                                "/w" gm/bagatelle-eca-herdr-test--dead-pid)))
                   "The goatbetween (pid 99999999) is gone: closed the chat it opened"))
    (should-not (buffer-live-p (car created)))))

(ert-deftest gm/bagatelle-eca-herdr--close-if-orphaned/says-which-chat-and-why ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (let ((said nil)
          (pid (string-to-number gm/bagatelle-eca-herdr-test--dead-pid)))
      (with-current-buffer (car buffers)
        (setq gm/bagatelle-eca-herdr--pid pid))
      (cl-letf (((symbol-function 'message)
                 (lambda (format &rest args) (push (apply #'format format args) said))))
        (should (gm/bagatelle-eca-herdr--close-if-orphaned (car buffers) pid)))
      (should (equal (seq-filter (lambda (m) (string-prefix-p "eca-herdr: closed" m)) said)
                     '("eca-herdr: closed chat \"Fix the tests\": its goatbetween (pid 99999999) is gone, killed before it got the chat"))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/keeps-a-chat-open-before ()
  ;; obligation: rule-success.KillBeforeAttach
  ;; A chat open before its herdr tab came stays open, the goatbetween
  ;; gone or not.
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-attach
                     "c1" "/w" gm/bagatelle-eca-herdr-test--dead-pid))
                   '((chat_id . "c1"))))
    (should (buffer-live-p (car buffers)))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/looks-again-after-a-delay ()
  ;; obligation: rule-success.KillBeforeAttach
  ;; The goatbetween runs as the attach ends, and is killed just after.
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (let ((timers nil))
      (cl-letf (((symbol-function 'run-at-time)
                 (lambda (delay _repeat fn &rest args) (push (list delay fn args) timers))))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-attach
                         "Brand new" "/w" (number-to-string (emacs-pid))))
                       '((chat_id . "new-id")))))
      (should (buffer-live-p (car created)))
      (pcase-let ((`((,delay ,fn ,args)) timers))
        (should (= delay gm/bagatelle-eca-herdr-orphan-delay))
        ;; Still running, then gone.
        (apply fn args)
        (should (buffer-live-p (car created)))
        (cl-letf (((symbol-function 'gm/bagatelle-eca-herdr--pid-alive-p) #'ignore))
          (apply fn args))
        (should-not (buffer-live-p (car created)))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/leaves-a-chat-another-tab-took-over ()
  ;; Herdr tab A reopens the chat and is killed; B, another, attaches to
  ;; it before A's timer looks again: the chat is B's now, and stays open.
  (gm/bagatelle-eca-herdr-test-with-chats nil
    (let ((timers nil))
      (cl-letf (((symbol-function 'run-at-time)
                 (lambda (_delay _repeat fn &rest args) (push (cons fn args) timers))))
        (gm/bagatelle-eca-herdr-goatbetween-attach
         "Brand new" "/w" (number-to-string (emacs-pid)))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-attach
                         "new-id" "/w" (number-to-string (1+ (emacs-pid)))))
                       '((chat_id . "new-id")))))
      (pcase-let ((`((,fn . ,args)) timers))
        (cl-letf (((symbol-function 'gm/bagatelle-eca-herdr--pid-alive-p)
                   (lambda (pid) (/= pid (emacs-pid)))))
          (apply fn args)))
      (should (buffer-live-p (car created))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/errors ()
  ;; obligation: rule-success.RefuseAmbiguousTitle
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Same" idle) ("c2" "Same" idle))
    (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                      (gm/bagatelle-eca-herdr-goatbetween-attach "Same" "/w" gm/bagatelle-eca-herdr-test--pid)))
                   "2 chats are titled \"Same\": c1, c2; name one by its id"))))

(defconst gm/bagatelle-eca-herdr-test--id "0f8e2a4c-1b3d-4e5f-8a9b-0c1d2e3f4a5b"
  "A chat id, UUID-shaped as ECA's are.")

(defvar gm/bagatelle-eca-herdr-test--slow nil
  "When non-nil, the fake server's chat/open fails as ECA's timeout does.")

(defvar gm/bagatelle-eca-herdr-test--down nil
  "The folders whose fake server fails every request.")

(defvar eca-api-response-timeout)

(defmacro gm/bagatelle-eca-herdr-test-with-server (saved &rest body)
  "Run BODY with fake sessions /a and /w whose servers keep SAVED chats.
SAVED is an alist of (FOLDER . CHATS), each chat an id, (ID . TITLE), or
the plist chat/list answers for it.  `requests' (bound in BODY)
collects each (FOLDER METHOD), oldest first, and `waits' each request's
`eca-api-response-timeout', newest first; `opened' is the buffer
chat/open made, and `shown' is non-nil once ECA would have shown it.
With `gm/bagatelle-eca-herdr-test--slow' non-nil, chat/open fails as ECA's timeout does.
The servers of `gm/bagatelle-eca-herdr-test--down' fail every request."
  (declare (indent 1) (debug t))
  `(let ((requests nil) (waits nil) (opened nil) (shown nil))
     (unwind-protect
         (cl-letf (((symbol-function 'eca-vals) #'identity)
                   ((symbol-function 'eca--session-workspace-folders) #'list)
                   ((symbol-function 'eca-chat--begin-opening) #'ignore)
                   ((symbol-function 'eca-chat--finish-opening) #'ignore)
                   ((symbol-function 'eca-chat-open) (lambda (_s) (setq shown t)))
                   ((symbol-function 'eca-api-request-sync)
                    (lambda (session &rest args)
                      (let ((method (plist-get args :method)))
                        (setq requests (append requests (list (list session method))))
                        (push (bound-and-true-p eca-api-response-timeout) waits)
                        (when (member session gm/bagatelle-eca-herdr-test--down)
                          (error "Server down"))
                        (pcase method
                          ("chat/list"
                           (list :chats (vconcat
                                         (mapcar (lambda (chat)
                                                   (cond ((keywordp (car-safe chat)) chat)
                                                         ((consp chat)
                                                          (list :id (car chat) :title (cdr chat)))
                                                         (t (list :id chat))))
                                                 (cdr (assoc session ,saved))))))
                          ("chat/open"
                           (when gm/bagatelle-eca-herdr-test--slow
                             (error "Timeout while waiting for response.  Method: chat/open"))
                           (setq opened (generate-new-buffer "reopened"))
                           (with-current-buffer opened
                             (setq-local eca-chat--id (plist-get (plist-get args :params)
                                                                 :chatId)))
                           (list :found t))))))
                   ((symbol-function 'eca-chat--handle-open-response)
                    (lambda (session _from chat-id response)
                      (should (plist-get response :found))
                      (eca-chat-open session)
                      (should (equal (buffer-local-value 'eca-chat--id opened) chat-id))
                      opened)))
           (let ((eca--sessions '("/a" "/w")))
             ,@body))
       (when (buffer-live-p opened) (kill-buffer opened)))))

(ert-deftest gm/bagatelle-eca-herdr--id-p/uuids-and-subagent-ids ()
  ;; obligation: rule-failure.RefuseUnknownId.2
  ;; obligation: invariant.NoChatIsTitledWithAnId
  (should (gm/bagatelle-eca-herdr--id-p gm/bagatelle-eca-herdr-test--id))
  ;; ECA's own subagent chats have 64 hex digits.
  (should (gm/bagatelle-eca-herdr--id-p (make-string 64 ?a)))
  (should-not (gm/bagatelle-eca-herdr--id-p (make-string 63 ?a)))
  (should (gm/bagatelle-eca-herdr--id-p (upcase gm/bagatelle-eca-herdr-test--id)))
  (should-not (gm/bagatelle-eca-herdr--id-p "Fix the tests"))
  (should-not (gm/bagatelle-eca-herdr--id-p "c1"))
  (should-not (gm/bagatelle-eca-herdr--id-p (concat gm/bagatelle-eca-herdr-test--id "x"))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/reopens-a-saved-chat-in-the-background ()
  ;; obligation: rule-success.ReopenSavedChat
  ;; obligation: rule-failure.RefuseUnknownId.3
  ;; obligation: transition-edge.Chat.saved.open
  ;; obligation: config-default.show_chats
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Other" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . (,gm/bagatelle-eca-herdr-test--id)) ("/w"))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach
                       gm/bagatelle-eca-herdr-test--id "/w/sub" gm/bagatelle-eca-herdr-test--pid))
                     `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
      ;; The session holding the cwd is asked first.
      (should (equal requests '(("/w" "chat/list") ("/a" "chat/list") ("/a" "chat/open"))))
      (should-not shown)
      (should-not created)
      (should (memq #'gm/bagatelle-eca-herdr--count-turn
                    (buffer-local-value 'eca-chat-finished-hook opened))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/shows-a-reopened-chat-when-asked ()
  (gm/bagatelle-eca-herdr-test-with-chats '()
    (gm/bagatelle-eca-herdr-test-with-server `(("/w" . (,gm/bagatelle-eca-herdr-test--id)))
      (let ((gm/bagatelle-eca-herdr-display-chats t))
        (gm/bagatelle-eca-herdr-goatbetween-attach gm/bagatelle-eca-herdr-test--id "/w" gm/bagatelle-eca-herdr-test--pid))
      (should shown))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-live-id-needs-no-server ()
  ;; obligation: rule-success.AttachToOpenChat
  ;; obligation: rule-failure.ReopenSavedChat.3
  ;; obligation: transition-rejected.Chat.presence
  (gm/bagatelle-eca-herdr-test-with-chats `((,gm/bagatelle-eca-herdr-test--id "Live" idle))
    (gm/bagatelle-eca-herdr-test-with-server '()
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach
                       gm/bagatelle-eca-herdr-test--id "/w" gm/bagatelle-eca-herdr-test--pid))
                     `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
      (should-not requests)
      ;; A title asks every server: a saved chat may have it too.
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "Live" "/w" gm/bagatelle-eca-herdr-test--pid))
                     `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
      (should (equal requests '(("/w" "chat/list") ("/a" "chat/list")))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-saved-title-is-reopened ()
  ;; obligation: rule-success.ReopenSavedChat
  ;; obligation: rule-failure.CreateChatForNewTitle.3
  ;; obligation: rule-failure.AttachToOpenChat.3
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Other" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . ((,gm/bagatelle-eca-herdr-test--id . "Saved")))
          ;; A server lists its open chats too.
          ("/w" . (("c1" . "Other"))))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "Saved" "/w" gm/bagatelle-eca-herdr-test--pid))
                     `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
      (should-not created)
      (setq requests nil)
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "Other" "/w" gm/bagatelle-eca-herdr-test--pid))
                     '((chat_id . "c1"))))
      (should-not (assoc "chat/open" (mapcar #'cdr requests))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-title-of-an-open-and-a-saved-chat ()
  ;; obligation: rule-success.RefuseAmbiguousTitle
  ;; obligation: rule-failure.AttachToOpenChat.2
  ;; obligation: rule-failure.ReopenSavedChat.2
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Twice" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . ((,gm/bagatelle-eca-herdr-test--id . "Twice"))))
      (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                        (gm/bagatelle-eca-herdr-goatbetween-attach "Twice" "/w" gm/bagatelle-eca-herdr-test--pid)))
                     (format "2 chats are titled \"Twice\": c1, %s; name one by its id"
                             gm/bagatelle-eca-herdr-test--id)))
      (should-not created))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-title-matches-without-regard-to-case ()
  ;; obligation: rule-success.AttachToOpenChat
  ;; obligation: rule-success.ReopenSavedChat
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "QA twin" idle)
                                            ("c2" "Écoles Ünï" idle)
                                            ("c3" "Other" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . ((,gm/bagatelle-eca-herdr-test--id . "Saved Épée"))))
      ;; An open chat, with ASCII and with non-ASCII letters...
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "qa TWIN" "/w" gm/bagatelle-eca-herdr-test--pid))
                     '((chat_id . "c1"))))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "éCOLES üNÏ" "/w" gm/bagatelle-eca-herdr-test--pid))
                     '((chat_id . "c2"))))
      (should-not created)
      ;; ...and a saved one, which is reopened.
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "SAVED épée" "/w" gm/bagatelle-eca-herdr-test--pid))
                     `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
      (should-not created)
      ;; Ids are not titles: they still match exactly.
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach "C1" "/w" gm/bagatelle-eca-herdr-test--pid))
                     '((chat_id . "new-id")))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/titles-that-differ-only-by-case-are-one-title ()
  ;; obligation: rule-success.RefuseAmbiguousTitle
  ;; Two open chats...
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "QA twin" idle) ("c2" "qa TWIN" idle))
    (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                      (gm/bagatelle-eca-herdr-goatbetween-attach "Qa Twin" "/w" gm/bagatelle-eca-herdr-test--pid)))
                   "2 chats are titled \"Qa Twin\": c1, c2; name one by its id"))
    (should-not created))
  ;; ...an open and a saved one...
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "QA twin" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . ((,gm/bagatelle-eca-herdr-test--id . "qa TWIN"))))
      (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                        (gm/bagatelle-eca-herdr-goatbetween-attach "QA TWIN" "/w" gm/bagatelle-eca-herdr-test--pid)))
                     (format "2 chats are titled \"QA TWIN\": c1, %s; name one by its id"
                             gm/bagatelle-eca-herdr-test--id)))
      (should-not created)))
  ;; ...and two saved ones.
  (gm/bagatelle-eca-herdr-test-with-chats '()
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/a" . ((,gm/bagatelle-eca-herdr-test--id . "Écoles")))
          ("/w" . (("c9" . "ÉCOLES"))))
      (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                        (gm/bagatelle-eca-herdr-goatbetween-attach "écoles" "/w" gm/bagatelle-eca-herdr-test--pid)))
                     (format "2 chats are titled \"écoles\": c9, %s; name one by its id"
                             gm/bagatelle-eca-herdr-test--id)))
      (should-not created))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-new-chat-keeps-the-title-as-typed ()
  ;; obligation: rule-success.CreateChatForNewTitle
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "QA twin" idle))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-attach "qa TWINS" "/w" gm/bagatelle-eca-herdr-test--pid))
                   '((chat_id . "new-id"))))
    (should (equal (alist-get 'title (gm/bagatelle-eca-herdr-test-decode
                                      (gm/bagatelle-eca-herdr-goatbetween-status "new-id")))
                   "qa TWINS"))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-failing-server ()
  ;; obligation: rule-success.ReopenSavedChat
  ;; obligation: rule-success.RefuseWhenSavedChatsCannotBeSearched
  (gm/bagatelle-eca-herdr-test-with-chats '()
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/w" . (,gm/bagatelle-eca-herdr-test--id)))
      (let ((gm/bagatelle-eca-herdr-test--down '("/a"))
            (gm/bagatelle-eca-herdr-open-timeout 3))
        ;; An id is still found on the server that answers...
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-attach
                         gm/bagatelle-eca-herdr-test--id "/a" gm/bagatelle-eca-herdr-test--pid))
                       `((chat_id . ,gm/bagatelle-eca-herdr-test--id))))
        ;; ...but a title is refused: the failing server may have it.
        (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                          (gm/bagatelle-eca-herdr-goatbetween-attach
                                           "New or not?" "/w" gm/bagatelle-eca-herdr-test--pid)))
                       "The ECA server of /a failed chat/list (waiting at most 3s): Server down"))
        (should-not created)
        ;; An id no answering server has names the servers that failed.
        (should (equal (alist-get 'error (gm/bagatelle-eca-herdr-test-decode
                                          (gm/bagatelle-eca-herdr-goatbetween-attach
                                           (make-string 64 ?b) "/w" gm/bagatelle-eca-herdr-test--pid)))
                       (concat "No live or saved ECA chat has the id " (make-string 64 ?b)
                               "; but The ECA server of /a failed chat/list"
                               " (waiting at most 3s): Server down")))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/an-unknown-id-is-an-error ()
  ;; obligation: rule-success.RefuseUnknownId
  ;; obligation: rule-failure.CreateChatForNewTitle.2
  ;; obligation: rule-failure.RefuseUnknownId.2
  ;; obligation: invariant.NoChatIsTitledWithAnId
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Other" idle))
    (gm/bagatelle-eca-herdr-test-with-server '(("/a") ("/w"))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-attach
                       gm/bagatelle-eca-herdr-test--id "/w" gm/bagatelle-eca-herdr-test--pid))
                     `((error . ,(concat "No live or saved ECA chat has the id "
                                         gm/bagatelle-eca-herdr-test--id)))))
      (should-not created)
      ;; A title that no chat has makes a chat, once every server said so.
      (setq requests nil)
      (gm/bagatelle-eca-herdr-goatbetween-attach "Brand new" "/w" gm/bagatelle-eca-herdr-test--pid)
      (should (= (length created) 1))
      (should (equal requests '(("/w" "chat/list") ("/a" "chat/list")))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/a-slow-server-is-an-error ()
  ;; obligation: rule-success.RefuseWhenSavedChatsCannotBeSearched
  (gm/bagatelle-eca-herdr-test-with-chats '()
    (gm/bagatelle-eca-herdr-test-with-server `(("/w" . (,gm/bagatelle-eca-herdr-test--id)))
      (let ((gm/bagatelle-eca-herdr-test--slow t) (gm/bagatelle-eca-herdr-open-timeout 3))
        (should (equal (alist-get 'error
                                  (gm/bagatelle-eca-herdr-test-decode
                                   (gm/bagatelle-eca-herdr-goatbetween-attach
                                    gm/bagatelle-eca-herdr-test--id "/w" gm/bagatelle-eca-herdr-test--pid)))
                       (concat "The ECA server of /w failed chat/open (waiting at most 3s): "
                               "Timeout while waiting for response.  Method: chat/open"))))
      ;; Bounded time: each request waits at most the open timeout.
      (should (equal waits '(3 3)))
      (should-not created))))


(ert-deftest gm/bagatelle-eca-herdr--session-for/holder-else-error ()
  ;; obligation: rule-success.CreateChatForNewTitle
  ;; obligation: rule-success.RefuseNewChatOutsideEverySession
  ;; obligation: rule-failure.CreateChatForNewTitle.4
  ;; A fake session is the list of its workspace folders.
  (cl-letf (((symbol-function 'eca-vals) #'identity)
            ((symbol-function 'eca--session-workspace-folders) #'identity))
    (let ((eca--sessions '(("/a") ("/w"))))
      (should (equal (gm/bagatelle-eca-herdr--session-for "/w/sub") '("/w")))
      (should (equal (gm/bagatelle-eca-herdr--session-for "/w") '("/w")))
      (should (equal (cadr (should-error (gm/bagatelle-eca-herdr--session-for "/elsewhere")))
                     "No ECA session holds /elsewhere; the sessions hold: /a /w")))
    (let ((eca--sessions '(("/w/foo") ("/w/foobar"))))
      (should (equal (gm/bagatelle-eca-herdr--session-for "/w/foobar/x") '("/w/foobar"))))
    (let ((eca--sessions nil))
      (should (equal (cadr (should-error (gm/bagatelle-eca-herdr--session-for "/w")))
                     "No running ECA session")))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-create/never-looks-for-a-chat ()
  ;; obligation: rule-failure.AttachToOpenChat.1
  ;; obligation: rule-failure.ReopenSavedChat.1
  ;; obligation: rule-failure.RefuseAmbiguousTitle.1
  ;; obligation: rule-failure.RefuseUnknownId.1
  ;; obligation: rule-failure.CreateChatForNewTitle.1
  ;; A herdr tab for a new chat gets a new, untitled one, whatever chats
  ;; there are.
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Same" idle) ("c2" "Same" idle))
    (gm/bagatelle-eca-herdr-test-with-server
        `(("/w" . ((,gm/bagatelle-eca-herdr-test--id . "Same"))))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-create
                       "/w" gm/bagatelle-eca-herdr-test--pid))
                     '((chat_id . "new-id"))))
      (should-not requests)
      (should (= (length created) 1))
      (with-current-buffer (car created)
        (should-not (bound-and-true-p eca-chat--custom-title))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-attach/outside-every-session ()
  ;; obligation: rule-success.RefuseNewChatOutsideEverySession
  ;; obligation: rule-failure.RefuseNewChatOutsideEverySession.1
  ;; obligation: rule-failure.RefuseNewChatOutsideEverySession.2
  ;; obligation: rule-failure.AttachToNewChat.2
  ;; obligation: rule-failure.CreateChatForNewTitle.4
  ;; A new chat needs a session that holds the cwd; a chat there already does not.
  (let ((session-for (symbol-function 'gm/bagatelle-eca-herdr--session-for))
        (outside "No ECA session holds /elsewhere; the sessions hold: /a /w"))
    (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
      (gm/bagatelle-eca-herdr-test-with-server '(("/a") ("/w"))
        (cl-letf (((symbol-function 'gm/bagatelle-eca-herdr--session-for) session-for))
          (dolist (call (list (lambda () (gm/bagatelle-eca-herdr-goatbetween-create
                                          "/elsewhere" gm/bagatelle-eca-herdr-test--pid))
                              (lambda () (gm/bagatelle-eca-herdr-goatbetween-attach
                                          "Brand new" "/elsewhere"
                                          gm/bagatelle-eca-herdr-test--pid))))
            (should (equal (gm/bagatelle-eca-herdr-test-decode (funcall call))
                           `((error . ,outside)))))
          (should-not created)
          (should (equal (gm/bagatelle-eca-herdr-test-decode
                          (gm/bagatelle-eca-herdr-goatbetween-attach
                           "Fix the tests" "/elsewhere" gm/bagatelle-eca-herdr-test--pid))
                         '((chat_id . "c1"))))
          (should (equal (gm/bagatelle-eca-herdr-test-decode
                          (gm/bagatelle-eca-herdr-goatbetween-create
                           "/w/sub" gm/bagatelle-eca-herdr-test--pid))
                         '((chat_id . "new-id")))))))))

(ert-deftest gm/bagatelle-eca-herdr/config-defaults ()
  ;; obligation: config-default.reopen_timeout
  ;; obligation: config-default.show_chats
  (should (equal (eval (car (get 'gm/bagatelle-eca-herdr-open-timeout 'standard-value)) t)
                 10))
  (should-not (eval (car (get 'gm/bagatelle-eca-herdr-display-chats 'standard-value)) t)))

;; A fake session here is (FOLDER . CHAT-BUFFERS).
(ert-deftest gm/bagatelle-eca-herdr-chats-in/the-holding-sessions-chats-newest-first ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("old" "Old one" idle)
                                            ("new" "New one" idle)
                                            ("far" "Elsewhere" idle))
    (pcase-let ((`(,old ,new ,far) buffers))
      (with-current-buffer old (setq buffer-display-time '(0 100)))
      (with-current-buffer new (setq buffer-display-time '(0 200)))
      (cl-letf (((symbol-function 'eca-vals) #'identity)
                ((symbol-function 'eca--session-workspace-folders)
                 (lambda (session) (list (car session))))
                ((symbol-function 'eca-chat-buffers) #'cdr))
        (let ((eca--sessions (list (list "/w" old new) (list "/x" far))))
          (should (equal (gm/bagatelle-eca-herdr-chats-in "/w/sub")
                         '(("new" "New one" (0 200)) ("old" "Old one" (0 100)))))
          (should-not (gm/bagatelle-eca-herdr-chats-in "/elsewhere")))
        (let ((eca--sessions nil))
          (should-not (gm/bagatelle-eca-herdr-chats-in "/w")))))))

;; chat/list's :updatedAt and :createdAt are milliseconds since the epoch.
(ert-deftest gm/bagatelle-eca-herdr-saved-chats-in/the-holding-servers-chats-newest-first ()
  ;; obligation: surface-guarantee.ResumeInHerdr.OffersOnlyChatsWithoutAHerdrTab
  (gm/bagatelle-eca-herdr-test-with-server
      '(("/w" (:id "old" :title "Old one" :updatedAt 100000)
              (:id "new" :title "New one" :updatedAt 300000)
              (:id "made" :title "Never updated" :createdAt 200000)
              (:id "bare"))
        ("/a" (:id "far" :title "Elsewhere" :updatedAt 400000)))
    (let ((gm/bagatelle-eca-herdr-open-timeout 3))
      (should (equal (mapcar (lambda (chat) (list (nth 0 chat) (nth 1 chat)
                                                  (float-time (nth 2 chat))))
                             (gm/bagatelle-eca-herdr-saved-chats-in "/w/sub"))
                     '(("new" "New one" 300.0) ("made" "Never updated" 200.0)
                       ("old" "Old one" 100.0) ("bare" nil 0.0))))
      ;; Only the servers whose workspace holds the directory are asked.
      (should (equal requests '(("/w" "chat/list"))))
      (should (equal waits '(3)))
      (should-not (gm/bagatelle-eca-herdr-saved-chats-in "/elsewhere"))
      (let ((eca--sessions nil))
        (should-not (gm/bagatelle-eca-herdr-saved-chats-in "/w"))))))

(ert-deftest gm/bagatelle-eca-herdr-saved-chats-in/a-failing-server-is-a-user-error ()
  ;; obligation: surface-guarantee.ResumeInHerdr.OffersOnlyChatsWithoutAHerdrTab
  (gm/bagatelle-eca-herdr-test-with-server '(("/w" "c1"))
    (let ((gm/bagatelle-eca-herdr-test--down '("/w"))
          (gm/bagatelle-eca-herdr-open-timeout 3))
      (should (equal (cadr (should-error (gm/bagatelle-eca-herdr-saved-chats-in "/w")
                                         :type 'user-error))
                     "The ECA server of /w failed chat/list (waiting at most 3s): Server down")))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-open-limit/one-request-per-server-and-one ()
  ;; obligation: rule-success.ReportTrouble
  (let ((gm/bagatelle-eca-herdr-open-timeout 3)
        (eca--sessions (list (list "/w") (list "/x"))))
    (cl-letf (((symbol-function 'gm/bagatelle-eca-herdr--require-eca) #'ignore)
              ((symbol-function 'eca-vals) #'identity))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-open-limit))
                     '((seconds . 9)))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-status/live-and-gone ()
  ;; obligation: entity-fields.Chat
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" waiting-approval))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-status "c1"))
                   '((live . t) (title . "Fix the tests") (status . "waiting-approval")
                     (turns . 0))))
    (kill-buffer (car buffers))
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-status "c1"))
                   '((live . :json-false))))))

;;;; Sending to a goatbetween's chat

(defun gm/bagatelle-eca-herdr-test-b64 (text)
  "Return TEXT as the goatbetween sends it: UTF-8 then base64."
  (base64-encode-string (encode-coding-string text 'utf-8) t))

(defvar-local gm/bagatelle-eca-herdr-test--field nil
  "Where the prompt field of a fake chat buffer starts, or nil.")

(defvar-local gm/bagatelle-eca-herdr-test--queue nil
  "The text ECA would hold queued in a fake chat buffer.")

(defun gm/bagatelle-eca-herdr-test-draft (buffer before context after)
  "Give fake chat BUFFER a prompt field holding a draft; return BUFFER.
The draft is BEFORE, then CONTEXT as an @context (with the
`eca-chat-context-item' text property ECA puts on one), then AFTER;
point is at the end of BEFORE.  The field follows a line of history."
  (with-current-buffer buffer
    (insert "an earlier turn\n")
    (setq-local gm/bagatelle-eca-herdr-test--field (point-marker))
    (insert before
            (propertize (concat "@" context)
                        'eca-chat-context-item (list :type "file" :path context))
            after)
    (goto-char (+ gm/bagatelle-eca-herdr-test--field (length before)))
    buffer))

(defun gm/bagatelle-eca-herdr-test-take-prompt ()
  "Return the contexts in the fake prompt field, then clear it.
As `eca-chat--send-prompt' and `eca-chat--queue-prompt' do: the first
reads every `eca-chat-context-item' from the field's start to the end
of the buffer, and both delete that text."
  (when gm/bagatelle-eca-herdr-test--field
    (let ((contexts nil) (pos gm/bagatelle-eca-herdr-test--field))
      (while (< pos (point-max))
        (when-let* ((context (get-text-property pos 'eca-chat-context-item)))
          (cl-pushnew context contexts :test #'equal))
        (setq pos (next-single-property-change pos 'eca-chat-context-item nil (point-max))))
      (goto-char gm/bagatelle-eca-herdr-test--field)
      (delete-region (point) (point-max))
      (nreverse contexts))))

(defmacro gm/bagatelle-eca-herdr-test-with-prompts (&rest body)
  "Run BODY with ECA's prompt functions stubbed.
Sent prompts go to `sent' and queued ones to `queued' (bound in BODY),
each as (CHAT-ID . TEXT); the contexts each sent prompt took from the
prompt field go to `sent-contexts'.  Sending and queueing clear the
prompt field, as in ECA.  `send-queued' (bound in BODY) is ECA's
`eca-chat--send-queued-prompt', to call at the end of a turn: pass it
to `gm/bagatelle-eca-herdr--send-queued' as the advised function."
  (declare (indent 0) (debug t))
  `(let* ((sent nil) (queued nil) (sent-contexts nil)
          (send-queued
           (lambda (session)
             (when gm/bagatelle-eca-herdr-test--queue
               (eca-chat--send-prompt session gm/bagatelle-eca-herdr-test--queue)
               (setq-local gm/bagatelle-eca-herdr-test--queue nil)))))
     (ignore send-queued)
     (cl-letf (((symbol-function 'eca-session) (lambda () 'session))
               ((symbol-function 'eca-chat--prompt-field-start-point)
                (lambda ()
                  (and gm/bagatelle-eca-herdr-test--field
                       (marker-position gm/bagatelle-eca-herdr-test--field))))
               ((symbol-function 'eca-chat--send-prompt)
                (lambda (_session text)
                  (push (gm/bagatelle-eca-herdr-test-take-prompt) sent-contexts)
                  (push (cons eca-chat--id text) sent)))
               ((symbol-function 'eca-chat--queue-prompt)
                (lambda (text)
                  (setq-local gm/bagatelle-eca-herdr-test--queue
                              (if gm/bagatelle-eca-herdr-test--queue
                                  (concat gm/bagatelle-eca-herdr-test--queue "\n" text)
                                text))
                  (gm/bagatelle-eca-herdr-test-take-prompt)
                  (push (cons eca-chat--id text) queued))))
       ,@body)))

(defun gm/bagatelle-eca-herdr-test-field-text ()
  "Return the fake prompt field's text, with its properties."
  (buffer-substring gm/bagatelle-eca-herdr-test--field (point-max)))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/sends-the-text-unchanged ()
  ;; obligation: surface-guarantee.HerdrTabForAgents.TextArrivesUnchanged
  ;; obligation: rule-failure.QueueMessageForBusyChat.3
  ;; obligation: entity-fields.Prompt
  ;; obligation: surface-exposure.ChatInEca
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (let ((text "<hc from=\"t3 lead\">Run «the» tests\n\\ \"now\"</hc>"))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-submit
                         "c1" (gm/bagatelle-eca-herdr-test-b64 text)))
                       '((queued . :json-false))))
        (should (equal sent (list (cons "c1" text))))
        (should-not queued)))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/queues-while-busy ()
  ;; obligation: entity-fields.Prompt
  ;; obligation: rule-success.QueueMessageForBusyChat
  ;; obligation: rule-failure.DeliverMessage.3
  ;; obligation: surface-exposure.ChatInEca
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (with-current-buffer (car buffers) (setq-local eca-chat--chat-loading t))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-submit
                       "c1" (gm/bagatelle-eca-herdr-test-b64 "next")))
                     '((queued . t))))
      (should (equal queued '(("c1" . "next"))))
      (should-not sent))))

;; The person's draft in the chat's own prompt field.  The draft is
;; "please fix @a.el now" with point after "please ".

(defun gm/bagatelle-eca-herdr-test-a-draft (buffer)
  "Give fake chat BUFFER the draft \"please fix @a.el now\"; return its text."
  (with-current-buffer (gm/bagatelle-eca-herdr-test-draft buffer "please fix " "a.el" " now")
    (goto-char (+ gm/bagatelle-eca-herdr-test--field (length "please ")))
    (gm/bagatelle-eca-herdr-test-field-text)))

(defun gm/bagatelle-eca-herdr-test-draft-kept (buffer draft)
  "Check that fake chat BUFFER still holds DRAFT, point after \"please \"."
  (with-current-buffer buffer
    (should (equal-including-properties (gm/bagatelle-eca-herdr-test-field-text) draft))
    (should (= (point) (+ gm/bagatelle-eca-herdr-test--field (length "please "))))
    (should (equal (buffer-substring-no-properties (point-min) gm/bagatelle-eca-herdr-test--field)
                   "an earlier turn\n"))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/keeps-the-draft-when-idle ()
  ;; obligation: surface-guarantee.HerdrTabForAgents.DraftStays
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (let ((draft (gm/bagatelle-eca-herdr-test-a-draft (car buffers)))
            (window (selected-window)))
        (set-window-buffer window (car buffers))
        (set-window-point window (with-current-buffer (car buffers) (point)))
        (gm/bagatelle-eca-herdr-goatbetween-submit
         "c1" (gm/bagatelle-eca-herdr-test-b64 "run the tests"))
        (should (equal sent '(("c1" . "run the tests"))))
        (should (equal sent-contexts '(nil)))
        (gm/bagatelle-eca-herdr-test-draft-kept (car buffers) draft)
        (should (= (window-point window) (with-current-buffer (car buffers) (point))))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/keeps-the-draft-when-busy ()
  ;; obligation: surface-guarantee.HerdrTabForAgents.DraftStays
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (let ((draft (gm/bagatelle-eca-herdr-test-a-draft (car buffers))))
        (with-current-buffer (car buffers) (setq-local eca-chat--chat-loading t))
        (gm/bagatelle-eca-herdr-goatbetween-submit
         "c1" (gm/bagatelle-eca-herdr-test-b64 "run the tests"))
        (should (equal queued '(("c1" . "run the tests"))))
        (gm/bagatelle-eca-herdr-test-draft-kept (car buffers) draft)
        ;; The turn ends: ECA sends what it queued.
        (with-current-buffer (car buffers)
          (gm/bagatelle-eca-herdr--send-queued send-queued 'session))
        (should (equal sent '(("c1" . "run the tests"))))
        (should (equal sent-contexts '(nil)))
        (gm/bagatelle-eca-herdr-test-draft-kept (car buffers) draft)))))

(ert-deftest gm/bagatelle-eca-herdr--send-queued/leaves-other-queues-to-eca ()
  ;; A prompt the person queued, in a chat where no goatbetween queued
  ;; text, goes out as ECA sends it: with the draft's contexts.
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (gm/bagatelle-eca-herdr-test-a-draft (car buffers))
      (with-current-buffer (car buffers)
        (setq-local gm/bagatelle-eca-herdr-test--queue "mine")
        (gm/bagatelle-eca-herdr--send-queued send-queued 'session)
        (should (equal sent '(("c1" . "mine"))))
        (should (equal sent-contexts '(((:type "file" :path "a.el")))))
        (should (equal (gm/bagatelle-eca-herdr-test-field-text) ""))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/keeps-the-draft-on-error ()
  ;; obligation: surface-guarantee.HerdrTabForAgents.DraftStays
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (let ((draft (gm/bagatelle-eca-herdr-test-a-draft (car buffers))))
        (cl-letf (((symbol-function 'eca-chat--send-prompt)
                   (lambda (_session _text)
                     (gm/bagatelle-eca-herdr-test-take-prompt)
                     (error "This chat is closed"))))
          (should (equal (gm/bagatelle-eca-herdr-test-decode
                          (gm/bagatelle-eca-herdr-goatbetween-submit
                           "c1" (gm/bagatelle-eca-herdr-test-b64 "x")))
                         '((error . "This chat is closed")))))
        (gm/bagatelle-eca-herdr-test-draft-kept (car buffers) draft)))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/an-empty-prompt-field ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-test-with-prompts
      (with-current-buffer (car buffers)
        (insert "an earlier turn\n")
        (setq-local gm/bagatelle-eca-herdr-test--field (point-marker)))
      (gm/bagatelle-eca-herdr-goatbetween-submit
       "c1" (gm/bagatelle-eca-herdr-test-b64 "run the tests"))
      (should (equal sent '(("c1" . "run the tests"))))
      (with-current-buffer (car buffers)
        (should (equal (buffer-string) "an earlier turn\n"))))))

;; The same against ECA's own chat buffer, with only its requests to
;; the server stubbed: this checks that the fake above clears the
;; field and takes contexts as ECA does.  It loads ECA, so it runs with
;; the live tests (BAGATELLE_LIVE=1, `task integration-test'), in an
;; Emacs where ECA being loaded spoils no unit test.

(declare-function eca-create-session "eca-util" (workspace-folders))
(declare-function eca-chat-mode "eca-chat" ())
(declare-function eca-chat--send-queued-prompt "eca-chat" (session))
(declare-function gm/bagatelle-test-deps-newest "test-deps" (elpa package))

;; The goatbetween tests fake `eca-chat-title' with "Empty chat" for an
;; untitled chat: ECA's own gives that placeholder, and no title variable.
(ert-deftest gm/bagatelle-eca-herdr--titled-p/ecas-placeholder-is-no-title ()
  :tags '(live)
  (unless (equal (getenv "BAGATELLE_LIVE") "1")
    (ert-skip "Runs only with BAGATELLE_LIVE=1 (task integration-test): it loads ECA"))
  (let* ((elpa (expand-file-name (or (getenv "HERDR_ELPA_DIR") "~/.emacs.d/elpa")))
         (home (make-temp-file "eca-home" t))
         ;; ECA must write nothing to the real ~/.emacs.d.
         (user-emacs-directory (file-name-as-directory home))
         (load-path (append (mapcar (lambda (package)
                                      (or (gm/bagatelle-test-deps-newest elpa package)
                                          (ert-skip (format "No %s package in %s" package elpa))))
                                    '("dash" "f" "s" "markdown-mode" "eca"))
                            load-path)))
    (require 'eca-chat)
    (with-temp-buffer
      (should (equal (eca-chat-title) "Empty chat"))
      (should-not (gm/bagatelle-eca-herdr--titled-p (current-buffer)))
      (setq-local eca-chat--title "Fix the tests")
      (should (gm/bagatelle-eca-herdr--titled-p (current-buffer)))
      (should (equal (gm/bagatelle-eca-herdr--chat-title (current-buffer)) "Fix the tests")))))

(ert-deftest gm/bagatelle-eca-herdr--submit-text/keeps-the-draft-in-ecas-own-chat ()
  ;; obligation: surface-guarantee.HerdrTabForAgents.DraftStays
  :tags '(live)
  (unless (equal (getenv "BAGATELLE_LIVE") "1")
    (ert-skip "Runs only with BAGATELLE_LIVE=1 (task integration-test): it loads ECA"))
  (let* ((elpa (expand-file-name (or (getenv "HERDR_ELPA_DIR") "~/.emacs.d/elpa")))
         (home (make-temp-file "eca-home" t))
         ;; ECA must write nothing to the real ~/.emacs.d.
         (user-emacs-directory (file-name-as-directory home))
         (load-path (append (mapcar (lambda (package)
                                      (or (gm/bagatelle-test-deps-newest elpa package)
                                          (ert-skip (format "No %s package in %s" package elpa))))
                                    '("dash" "f" "s" "markdown-mode" "eca"))
                            load-path))
         (context-file (expand-file-name "x.el" home))
         (requests nil)
         (buffer (generate-new-buffer "eca-chat-test")))
    (write-region "" nil context-file)
    (require 'eca-chat)
    (unwind-protect
        (let ((session (eca-create-session (list home))))
          (cl-letf (((symbol-function 'eca-session) (lambda () session))
                    ((symbol-function 'eca-api-request-async)
                     (lambda (_session &rest args)
                       (push (plist-get args :params) requests))))
            (with-current-buffer buffer
              (eca-chat-mode)
              (setq-local eca-chat--id "c1")
              (let* ((sent-paths
                      (lambda ()
                        (mapcar (lambda (context) (plist-get context :path))
                                (plist-get (car requests) :contexts))))
                     (type-draft
                      (lambda ()
                        (let ((start (eca-chat--prompt-field-start-point)))
                          (goto-char (point-max))
                          (insert "please fix "
                                  (propertize "@x.el" 'eca-chat-context-item
                                              (list :type "file" :path context-file))
                                  " now")
                          (goto-char (+ start (length "please ")))
                          (buffer-substring start (point-max)))))
                     (check-kept
                      (lambda (draft)
                        (should (equal-including-properties
                                 (buffer-substring (eca-chat--prompt-field-start-point) (point-max))
                                 draft))
                        (should (= (point) (+ (eca-chat--prompt-field-start-point)
                                              (length "please ")))))))
                ;; ECA's own send, as the fake does it: it takes the
                ;; draft's context, and clears the field.
                (funcall type-draft)
                (eca-chat--send-prompt session "by hand")
                (should (member context-file (funcall sent-paths)))
                (should (= (eca-chat--prompt-field-start-point) (point-max)))
                (setq-local eca-chat--chat-loading nil)
                ;; Idle: the text goes out alone, the draft stays.
                (let ((draft (funcall type-draft)))
                  (should-not (gm/bagatelle-eca-herdr--submit-text buffer "run the tests"))
                  (should (equal (plist-get (car requests) :message) "run the tests"))
                  (should-not (member context-file (funcall sent-paths)))
                  (funcall check-kept draft)
                  ;; Busy: queued, then sent when the turn ends.
                  (setq-local eca-chat--chat-loading t)
                  (setq requests nil)
                  (should (gm/bagatelle-eca-herdr--submit-text buffer "and the docs"))
                  (should-not requests)
                  (funcall check-kept draft)
                  (eca-chat--send-queued-prompt session)
                  (should (equal (plist-get (car requests) :message) "and the docs"))
                  (should-not (member context-file (funcall sent-paths)))
                  (funcall check-kept draft))))))
      (kill-buffer buffer)
      (delete-directory home t))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-submit/no-such-chat ()
  (gm/bagatelle-eca-herdr-test-with-chats '()
    (should (equal (gm/bagatelle-eca-herdr-test-decode
                    (gm/bagatelle-eca-herdr-goatbetween-submit
                     "gone" (gm/bagatelle-eca-herdr-test-b64 "x")))
                   '((error . "No live chat gone"))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-status/counts-finished-turns ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-goatbetween-attach "c1" "/w" gm/bagatelle-eca-herdr-test--pid)
    ;; Attaching twice must not count each turn twice.
    (gm/bagatelle-eca-herdr-goatbetween-attach "c1" "/w" gm/bagatelle-eca-herdr-test--pid)
    (with-current-buffer (car buffers)
      (run-hooks 'eca-chat-finished-hook)
      (run-hooks 'eca-chat-finished-hook))
    (should (equal (alist-get 'turns (gm/bagatelle-eca-herdr-test-decode
                                      (gm/bagatelle-eca-herdr-goatbetween-status "c1")))
                   2))))

;;;; Stopping and closing a goatbetween's chat

(defmacro gm/bagatelle-eca-herdr-test-with-stops (&rest body)
  "Run BODY with ECA's stop stubbed: the ids of stopped chats go to `stopped'.
Also records in `kill-command' the `this-command' each chat buffer is
killed under."
  (declare (indent 0) (debug t))
  `(let ((stopped nil) (kill-command nil))
     (cl-letf (((symbol-function 'eca-session) (lambda () 'session))
               ((symbol-function 'eca-chat--stop-prompt)
                (lambda (_session) (push eca-chat--id stopped))))
       (let ((kill-buffer-hook
              (cons (lambda () (when (local-variable-p 'eca-chat--id)
                                 (push this-command kill-command)))
                    kill-buffer-hook)))
         ,@body))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-stop/stops-a-running-turn ()
  ;; obligation: rule-success.InterruptStopsTheTurn
  ;; obligation: rule-failure.InterruptStopsTheTurn.2
  ;; obligation: derived.Chat.is_busy
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running)
                                            ("c2" "Asking" waiting-answer)
                                            ("c3" "Quiet" idle))
    (gm/bagatelle-eca-herdr-test-with-stops
      (with-current-buffer (nth 0 buffers) (setq-local eca-chat--chat-loading t))
      (with-current-buffer (nth 1 buffers)
        (setq-local eca-chat--pending-questions '(q1)))
      (with-current-buffer (nth 2 buffers)
        (setq-local eca-chat--pending-questions nil))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-stop "c1"))
                     '((stopped . t))))
      ;; A turn that waits on a question is stopped too, as ECA does.
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-stop "c2"))
                     '((stopped . t))))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-stop "c3"))
                     '((stopped . :json-false))))
      (should (equal stopped '("c2" "c1")))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-stop "gone"))
                     '((error . "No live chat gone")))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-close/stops-then-kills-the-buffer ()
  ;; obligation: rule-success.KillClosesTheChat
  ;; obligation: rule-failure.ClosingTheChatEndsItsHerdrTab.1
  ;; obligation: transition-rejected.Chat.presence
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running))
    (gm/bagatelle-eca-herdr-test-with-stops
      (with-current-buffer (car buffers)
        (setq-local eca-chat--chat-loading t)
        (setq-local eca-chat--pending-questions nil))
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-close "c1"))
                     '((closed . t))))
      (should (equal stopped '("c1")))
      (should-not (buffer-live-p (car buffers)))
      ;; Killed as a person kills it, so ECA tidies its session.
      (should (equal kill-command (list #'kill-buffer)))
      ;; A chat gone already is no error: the herdr tab only has to end.
      (should (equal (gm/bagatelle-eca-herdr-test-decode
                      (gm/bagatelle-eca-herdr-goatbetween-close "c1"))
                     '((closed . :json-false)))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-close/kills-when-the-stop-fails ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" running))
    (gm/bagatelle-eca-herdr-test-with-stops
      (with-current-buffer (car buffers) (setq-local eca-chat--chat-loading t))
      (cl-letf (((symbol-function 'eca-chat--stop-prompt)
                 (lambda (_session) (error "ECA server gone"))))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-close "c1"))
                       '((closed . t))))
        (should-not (buffer-live-p (car buffers)))))))

(ert-deftest gm/bagatelle-eca-herdr-goatbetween-close/ignores-kill-queries ()
  (gm/bagatelle-eca-herdr-test-with-chats '(("c1" "Fix the tests" idle))
    (gm/bagatelle-eca-herdr-test-with-stops
      (let ((kill-buffer-query-functions
             (cons (lambda () (not (local-variable-p 'eca-chat--id)))
                   kill-buffer-query-functions)))
        (should (equal (gm/bagatelle-eca-herdr-test-decode
                        (gm/bagatelle-eca-herdr-goatbetween-close "c1"))
                       '((closed . t))))
        (should-not (buffer-live-p (car buffers)))))))

(provide 'bagatelle--eca-herdr-beads-eca-herdr-test)
;;; bagatelle--eca-herdr-beads-eca-herdr-test.el ends here
