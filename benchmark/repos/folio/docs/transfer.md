# Transfer

Before the night shift, finish all work and call save on a local volume. A successful
save must be restorable using load. The reader accepts at most 65536 bytes. If the
room has outgrown the transfer envelope, signal an error and keep the last snapshot.
The transfer includes withdrawal markers. Keep the previous file on an interrupted
write. Power loss and concurrent writers are outside the operating model.
