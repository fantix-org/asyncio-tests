"""Optional loop capabilities and the tests that need them."""

# capability name -> what cannot pass on a loop without it: IDs of tests, and
# names of groups of which no test can.  A capability is named after the
# first loop method of its family.
#
# CPython skips these tests in the concrete classes of the stock loops that
# lack the capability, for example ProactorEventLoopTests in test_events.
# Classes built from the shared mixins do not inherit those skips.
# @lat: [[adapter#Unsupported capabilities]]
CAPABILITIES = {
    # loop.add_reader(), add_writer() and their remove_*() counterparts.
    'add_reader': (
        'events.test_reader_callback',
        'events.test_remove_fds_after_closing',
        'events.test_writer_callback',
        'reader_writer',
    ),
}
