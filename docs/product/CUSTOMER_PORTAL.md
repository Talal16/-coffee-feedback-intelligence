# Customer portal (PWA) and the customer loop

The QR portal (`apps/customer-portal`) is an installable PWA in Arabic and English (RTL). It shows the business
logo (from Owner branding) and the Rafiq mark with «رفيق بيسمعك · Powered by Coffee Feedback Intelligence».

## Customer flow
1. Scan the branch QR → `/q/{token}`. The installed app opens on the last QR used (`start_url: /`).
2. Rate with a face (1–5), optional text, optional photo (JPEG/PNG/WebP ≤ 5 MB, up to 3 per feedback).
3. `POST /public/qr/{token}/feedback` returns a `case_id` and a one-time `receipt`. The device keeps the receipt,
   so anonymous customers can still follow their feedback on that device. Nothing else is required.
4. Optional registration: name plus phone or email, with **explicit consent to store** (required to register) and a
   **separate, optional consent to be contacted**. Only the contact consent with a phone records a WhatsApp opt-in
   (`opt_in_source = customer_portal_consent`); team contacts are never changed.
5. "My feedback" lists every case for this device (receipts) or customer (token), with status
   received → working on it → resolved.
6. "Delete my details" erases the name and contact data, unlinks the feedback and withdraws the WhatsApp opt-in.

## Security and privacy
- Device secrets (receipt, customer token) are random, stored server-side only as SHA-256 hashes, and sent in request
  bodies (never URLs). A wrong secret gets the same 404 as a missing case.
- Public endpoints are rate-limited per IP and QR. All lookups are scoped by the QR's tenant.
- Photos are decoded and re-encoded to JPEG; EXIF (including GPS) is dropped.
- Owner endpoints `/api/v1/customer-care/*` are admin/owner only for reads and writes (they expose customer cases).
  The dashboard shows only whether contact details exist, never the phone or email.
- Customer text is data, rendered as text, never treated as instructions.
- The service worker caches only the app shell; API responses are never cached.

Tables: `portal_customers`, `feedback_cases`, `feedback_attachments` (migration `0026_customer_portal`).

## Customer ↔ owner thread and closing the loop
- Every case has one thread (`feedback_messages`: customer, staff or Rafiq). Owners and managers (admin) reply from
  Dashboard → Customers → Conversation (`POST /api/v1/customer-care/cases/{id}/messages`). The reply shows in the PWA
  at once; a first reply moves a new case to "working on it". Customers answer in the same thread with their receipt
  or customer token (`POST /public/qr/{token}/cases/{id}/messages`).
- **WhatsApp** goes only through the existing channel (`cfi.services.whatsapp_owner.request_message`): the customer's
  own contact consent and opt-in, the 24-hour window, and the approval gate. Nothing is sent by the thread code: it
  creates a `pending_approval` request that an owner/admin approves in the WhatsApp tab. Outside the window, an
  owner-chosen approved template is used if the tenant setting `whatsapp_case_template` = `name:language` exists;
  otherwise the reason is recorded (`not_sent:…`) and shown to the owner. Anonymous customers never get WhatsApp.
- **Closing the loop:** "Create improvement" on a case proposes an Issue with that feedback as evidence (it still
  needs the owner's approval, per the action approval rule). When an **approved** Issue moves to `resolved`/`closed`,
  every case whose feedback is in its evidence is resolved and Rafiq posts «اتصلّحت، جرّب تاني وقولنا» once
  (`fixed_notified_at`), in the app and through the WhatsApp gate. Hook: `customer_thread.notify_fixed`, called from
  `PATCH /api/v1/issues/{id}`; other flows that complete an Issue can call the same function.
