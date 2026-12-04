# Outbound Webhook SSRF and DNS-Pinning Controls

**Status:** Implemented in PR #12; CI evidence pending at the time this document was authored.

## Risk addressed

A hostname can resolve to a public address during validation and resolve to a private address when the HTTP client later opens the connection (DNS rebinding / time-of-check-to-time-of-use). Validating with getaddrinfo and then passing the original hostname to a separate HTTP client leaves that gap open.

## Delivery behavior

PR #12 changes the delivery path to:
1. Parse the destination and require HTTPS, no URL credentials, and port 443 only.
2. Resolve the hostname immediately before delivery.
3. Reject the destination if any returned address is non-global, or if resolution fails/returns no addresses.
4. Select one of the validated public addresses and construct the request URL with that IP literal, so the TCP connection does not perform a second hostname lookup.
5. Preserve the original hostname in the HTTP Host header and the TLS SNI/certificate hostname.
6. Disable redirects, environment proxy inheritance and HTTP/2 for this request path.

Endpoint creation still performs early validation for user feedback; the worker repeats resolution and pinning at send time. Redirects are not followed.

## Tests

- Assert DNS resolution yields an IP-pinned URL while preserving the original hostname separately.
- Reject mixed DNS answers containing both public and private addresses.
- Verify the worker sends to the IP literal while setting Host and SNI to the original hostname.
- Existing HTTPS/localhost validation and signed-delivery/retry tests remain in place.

## Remaining limitations

- This does not replace network-level egress policy/firewalling.
- It does not establish a provider allowlist or restrict destinations to customer-owned domains.
- Production DNS resolver behavior, outbound network policy, and real external receiver interoperability still require staging verification.
- No production webhook delivery or customer endpoint was contacted by CI.
