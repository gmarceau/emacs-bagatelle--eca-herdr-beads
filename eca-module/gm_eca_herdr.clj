(ns gm.eca-herdr
  "ECA chats send as their goatbetween tabs in herdr-core.

  A goatbetween (goatbetween/ in emacs-bagatelle--eca-herdr-beads) is the
  herdr-core tab of one ECA chat.  It labels its tab eca.chat=<chat id>
  and eca.socket=<the core's socket>.  Before ECA runs a shell command
  for a chat, this module looks that tab up with `hc ls --label` and
  gives the command the tab's HC_TERMINAL_ID and HC_TERMINAL_SOCKET.
  The chat's `hc send` then arrives tagged with the tab, what it starts
  with `hc run` is the tab's child, and the core's notes about those
  children are typed into the tab, which hands them to the chat as its
  next prompt.

  A command of a chat with no tab, or of no chat, gets both variables
  empty, which hc reads as unset: otherwise it would send as the
  terminal Emacs was started from.  ECA's :env adds to the server's
  environment and cannot remove a variable.

  Install: link this file into ~/.config/eca/modules/ (task
  install:eca-module).  /hc-tab shows which tab the chat sends as."
  (:require
   [cheshire.core :as json]
   [clojure.string :as string]
   [eca.api :as eca]))

(def ^:private lookup-var
  "Set on the module's own hc calls, so its handler leaves them alone."
  "GM_ECA_HERDR_LOOKUP")

(defn- sh-quote
  "`s` quoted for bash."
  [s]
  (str "'" (string/replace (str s) "'" "'\\''") "'"))

(defn- hc-json
  "Runs hc with `args` and returns its JSON output, string keys; nil when
  hc fails or is missing."
  [ctx & args]
  (let [{:keys [exit out]} (eca/shell! ctx (string/join " " (map sh-quote (cons "hc" args)))
                                       {:env {lookup-var "1"} :timeout-ms 3000})]
    (when (= 0 exit)
      (try (json/parse-string out) (catch Exception _ nil)))))

(defn tab-of
  "The goatbetween tab of chat `chat-id`, `{:terminal :socket}`, or nil.
  With two tabs for the chat, the first hc lists wins."
  [ctx chat-id]
  (when chat-id
    (when-let [address (some-> (hc-json ctx "ls" "--json" "--label" (str "eca.chat=" chat-id))
                               (get "terminals") first (get "address"))]
      (when-let [socket (some-> (hc-json ctx "get" "--json" address)
                                (get "labels") (get "eca.socket"))]
        {:terminal address :socket socket}))))

(defn before-exec
  "The :shell/before-exec handler: the chat's tab's identity, or none."
  [ctx {:keys [chat-id env]}]
  (when-not (get env lookup-var)
    (let [tab (tab-of ctx chat-id)]
      {:env (merge env {"HC_TERMINAL_ID" (or (:terminal tab) "")
                        "HC_TERMINAL_SOCKET" (or (:socket tab) "")})})))

(def module
  {:id :gm/eca-herdr
   :description "ECA chats send as their goatbetween tabs in herdr-core."
   :event-handlers {:shell/before-exec before-exec}
   :commands
   {"hc-tab" {:description "Show which herdr-core tab this chat's hc commands go out as."
              :handler (fn [ctx _args]
                         (let [{:keys [out]} (eca/shell! ctx "printf 'HC_TERMINAL_ID=%s HC_TERMINAL_SOCKET=%s' \"$HC_TERMINAL_ID\" \"$HC_TERMINAL_SOCKET\"")]
                           (string/trim (str out))))}}})
