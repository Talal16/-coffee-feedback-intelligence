# Facebook Page ratings (Meta)

Adapter: `cfi/services/connectors/meta_page_ratings.py`. Read-only; reads `GET /{page-id}/ratings` with bounded paging.

## Before an owner can enable it

1. **Meta app.** The owner (or CFI operator for the owner) creates a Meta app. This is an external account action: needs explicit owner approval.
2. **Permissions.** The Page ratings edge needs page-read permissions. Per Meta's error reference, the candidates are `pages_read_engagement`, `pages_read_user_content` and `pages_manage_metadata`. Confirm which one applies in the App Review section before requesting it.
3. **Review.** Meta requires App Review for page-read permissions on live apps. Sources were inconsistent on exactly which feature covers this edge, so confirm in the developer dashboard. Do not submit or claim approval without Meta's response.
4. **Page access token.** Use a Page access token for the owner's Page, not a user token. Store it encrypted through the connector config, never in Git.
5. **Verify the shape.** The adapter reads `id`, `rating`, `review_text` and `created_time`. Compare with one live response from the owner's Page before production use.

## Rules the adapter enforces

- Page IDs must be numeric. Next-page links must stay on the Graph host, or the request is refused.
- Reviewer identity is dropped. Only rating, text and time are stored.
- Errors carry a short code only. Tokens and response bodies are never included.

## Not covered

- Instagram comments and Messenger. These need separate permissions and review.
- Webhooks for new ratings. Polling only, through the scheduler once it is wired for this adapter.
