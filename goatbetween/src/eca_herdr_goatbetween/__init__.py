"""The goatbetween: a herdr-core tab that stands in for an ECA chat.

Each ECA chat gets a tab in herdr-core run by this program.  The tab
shows one status line, reports the chat's state to the core (OSC 7501)
and carries what `hc send' types into it over to the chat in Emacs,
through emacsclient.  It does not render the chat.
"""
