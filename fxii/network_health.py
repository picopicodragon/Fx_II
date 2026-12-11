"""Host-wide counter deltas; no extra network probes."""
def sample_network(previous,now,sent,received):
    current=(now,sent,received)
    out=dict(network_tx_bps=None,network_rx_bps=None,network_interval_seconds=None)
    if previous:
        elapsed=now-previous[0]
        if 0<elapsed<=180 and sent>=previous[1] and received>=previous[2]:
            out.update(network_tx_bps=8*(sent-previous[1])/elapsed,network_rx_bps=8*(received-previous[2])/elapsed,network_interval_seconds=elapsed)
    return current,out
