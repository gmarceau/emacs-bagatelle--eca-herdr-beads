(ns gm.eca-herdr
  "ECA chats send as their goatbetweens, their herdr tabs.

  A goatbetween (goatbetween/ in emacs-bagatelle--eca-herdr-beads) is the
  herdr tab of one ECA chat.  It labels itself eca.chat=<chat id>
  and eca.socket=<the core's socket>.  Before ECA runs a shell command
  for a chat, this module looks that herdr tab up with `hc ls --label`
  and gives the command its HC_TERMINAL_ID and HC_TERMINAL_SOCKET.
  The chat's `hc send` then arrives tagged with the herdr tab, what it
  starts with `hc run` is that tab's child, and the core's notes about
  those children are typed into it: the goatbetween hands them to the
  chat as its next prompt.

  A command of a chat with no herdr tab, or of no chat, gets both
  variables empty, which hc reads as unset: otherwise it would send as
  the terminal Emacs was started from.  ECA's :env adds to the
  server's environment and cannot remove a variable.

  When the lookup fails (hc missing, failing, timing out or printing
  no JSON; a herdr tab with no eca.socket label), whether the chat has one
  is unknown, and its hc commands fail and say why: the command runs
  after an exported bash function `hc` that only prints the reason and
  returns 1.  Its other commands run as they would.

  Install: link this file into ~/.config/eca/modules/ (task
  install:eca-module).  /hc-registration shows which herdr tab the chat sends as."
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
  "Runs hc with `args` and returns its JSON output, string keys.  Throws
  ex-info, saying why, when hc fails, is missing or times out, or
  prints no JSON."
  [ctx & args]
  (let [line (string/join " " (cons "hc" args))
        {:keys [exit out err]} (eca/shell! ctx (string/join " " (map sh-quote (cons "hc" args)))
                                           {:env {lookup-var "1"} :timeout-ms 3000})]
    (when-not (= 0 exit)
      (throw (ex-info (str line " failed" (when exit (str " (exit " exit ")"))
                           ": " (string/trim (str err)))
                      {})))
    (try (json/parse-string out)
         (catch Exception _
           (throw (ex-info (str line " printed no JSON: " (string/trim (str out))) {}))))))

(defn tab-of
  "The herdr tab of chat `chat-id`, `{:terminal :socket}`, or nil
  when it has none.  Throws ex-info, saying why, when the lookup fails.
  With two herdr tabs for the chat, the first hc lists wins."
  [ctx chat-id]
  (when chat-id
    (let [terminals (get (hc-json ctx "ls" "--json" "--label" (str "eca.chat=" chat-id))
                         "terminals")]
      (when-not (sequential? terminals)
        (throw (ex-info "hc ls printed no list of terminals" {})))
      (when-let [address (some-> terminals first (get "address"))]
        (let [socket (some-> (hc-json ctx "get" "--json" address) (get "labels") (get "eca.socket"))]
          (when-not socket
            (throw (ex-info (str "herdr tab " address " has no eca.socket label") {})))
          {:terminal address :socket socket})))))

(defn- refusing-hc
  "`command` run after a bash function `hc`, exported to the scripts it
  runs, that prints why chat `chat-id`'s herdr tab is unknown and returns 1."
  [command chat-id why]
  (str "hc() { printf '%s\\n' "
       (sh-quote (str "gm/eca-herdr: hc refused: cannot tell which herdr tab chat " chat-id
                      " sends as: " why))
       " >&2; return 1; }\nexport -f hc\n" command))

(defn before-exec
  "The :shell/before-exec handler: the chat's herdr tab's identity, none, or,
  when the lookup fails, an `hc` that fails."
  [ctx {:keys [chat-id env command]}]
  (when-not (get env lookup-var)
    (let [nobody (merge env {"HC_TERMINAL_ID" "" "HC_TERMINAL_SOCKET" ""})]
      (try
        (let [tab (tab-of ctx chat-id)]
          {:env (merge nobody (when tab {"HC_TERMINAL_ID" (:terminal tab)
                                         "HC_TERMINAL_SOCKET" (:socket tab)}))})
        (catch clojure.lang.ExceptionInfo e
          {:env nobody :command (refusing-hc command chat-id (ex-message e))})))))

(def module
  {:id :gm/eca-herdr
   :description "ECA chats send as their goatbetweens, their herdr tabs."
   :event-handlers {:shell/before-exec before-exec}
   :commands
   {"hc-registration" {:description "Show which herdr tab this chat's hc commands go out as, or why they fail."
                       :handler (fn [ctx _args]
                                  (let [{:keys [out err]} (eca/shell! ctx (str "if [ \"$(type -t hc)\" = function ]; then hc; else "
                                                                           "printf 'HC_TERMINAL_ID=%s HC_TERMINAL_SOCKET=%s' \"$HC_TERMINAL_ID\" \"$HC_TERMINAL_SOCKET\"; fi"))]
                                    (string/trim (str out err))))}}})
