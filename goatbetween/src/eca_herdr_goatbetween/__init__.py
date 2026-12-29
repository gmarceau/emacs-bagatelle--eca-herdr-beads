"""The goatbetween: a herdr tab that stands in for an ECA chat.

Each ECA chat gets a herdr tab run by this program.  The herdr tab
shows one status line, reports the chat's state to the core (OSC 7501)
and carries what `hc send' types into it over to the chat in Emacs,
through emacsclient.  It does not render the chat.
"""
