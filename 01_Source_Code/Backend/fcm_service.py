import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import httpx
from sqlalchemy.orm import Session

from action_models import ActionNotificationLog


def send_fcm_push(
    db: Session,
    *,
    grievance_id: str,
    fcm_token: Optional[str],
    title: str,
    body: str,
    language: str = "en",
    data: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Sends a Firebase Cloud Messaging (FCM) push notification if configured
    (`FCM_SERVER_KEY` or `FIREBASE_PROJECT_ID` + access token) and the citizen has
    registered an `fcm_token`; otherwise records a simulated PUSH log in
    `ActionNotificationLog` so the pipeline never fails offline/in demo.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    server_key = (os.getenv("FCM_SERVER_KEY") or "").strip()
    delivery_status = "SIMULATED_NO_FCM_CONFIG"

    if fcm_token and server_key:
        try:
            resp = httpx.post(
                "https://fcm.googleapis.com/fcm/send",
                headers={
                    "Authorization": f"key={server_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "to": fcm_token,
                    "notification": {"title": title, "body": body},
                    "data": {"grievance_id": grievance_id, **(data or {})},
                },
                timeout=6.0,
            )
            delivery_status = "SENT" if 200 <= resp.status_code < 300 else f"FAILED_{resp.status_code}"
        except Exception:
            delivery_status = "FAILED_NETWORK"
    elif not fcm_token:
        delivery_status = "SIMULATED_NO_DEVICE_TOKEN"

    row = ActionNotificationLog(
        grievance_id=grievance_id,
        channel="PUSH",
        recipient_role="CITIZEN",
        recipient_address=fcm_token[:24] + "..." if fcm_token and len(fcm_token) > 24 else (fcm_token or "FCM_UNREGISTERED"),
        language=language or "en",
        subject=title,
        message_body=body,
        delivery_status=delivery_status,
        created_at=now_str,
    )
    db.add(row)
    db.flush()
    notif_id = row.notification_id
    db.commit()
    return {"status": delivery_status, "notification_id": notif_id}
