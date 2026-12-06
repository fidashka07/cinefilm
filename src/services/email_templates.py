"""Branded HTML emails for CINEFILM notifications."""

from markupsafe import escape

GOLD = "#e8a45b"
GOLD_LIGHT = "#f4c18d"
BACKGROUND = "#100f12"
SURFACE = "#19171c"
TEXT = "#f5f1ea"
MUTED = "#a5a1aa"


def render_email(
    *,
    preheader,
    eyebrow,
    heading,
    message,
    cta_label,
    cta_url,
    image_url=None,
    footer_note="You are receiving this because of activity on your "
    "CINEFILM account.",
):
    """Return a responsive, table-based HTML email.

    Every dynamic value is escaped. Styles are inline because most mail
    clients ignore <style> blocks.
    """

    preheader = escape(preheader)
    eyebrow = escape(eyebrow)
    heading = escape(heading)
    message = escape(message)
    cta_label = escape(cta_label)
    cta_url = escape(cta_url)

    image_block = ""

    if image_url:
        image_block = (
            '<tr><td align="center" style="padding:0 0 26px;">'
            f'<img src="{escape(image_url)}" width="150" alt="" '
            'style="display:block;width:150px;max-width:100%;'
            f'border-radius:6px;border:1px solid {GOLD};">'
            "</td></tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CINEFILM</title>
</head>
<body style="margin:0;padding:0;background:{BACKGROUND};">
<span style="display:none;max-height:0;overflow:hidden;opacity:0;">{preheader}</span>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{BACKGROUND};">
<tr><td align="center" style="padding:36px 14px;">
  <table role="presentation" width="560" cellspacing="0" cellpadding="0" style="width:100%;max-width:560px;">
    <tr><td align="center" style="padding:0 0 22px;font-family:Georgia,'Times New Roman',serif;font-size:26px;letter-spacing:6px;color:{TEXT};">
      CINEFILM<span style="color:{GOLD};">.</span>
    </td></tr>
    <tr><td style="background:{SURFACE};border:1px solid rgba(255,255,255,0.08);border-top:3px solid {GOLD};border-radius:12px;padding:38px 34px;">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
        {image_block}
        <tr><td align="center" style="padding:0 0 10px;font-family:Arial,Helvetica,sans-serif;font-size:11px;letter-spacing:3px;color:{GOLD};font-weight:bold;">{eyebrow}</td></tr>
        <tr><td align="center" style="padding:0 0 14px;font-family:Georgia,'Times New Roman',serif;font-size:28px;line-height:1.25;color:{TEXT};">{heading}</td></tr>
        <tr><td align="center" style="padding:0 0 30px;font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.7;color:{MUTED};">{message}</td></tr>
        <tr><td align="center">
          <a href="{cta_url}" style="display:inline-block;background:{GOLD};color:#1a1410;font-family:Arial,Helvetica,sans-serif;font-size:13px;font-weight:bold;letter-spacing:2px;text-decoration:none;padding:15px 30px;border-radius:6px;">{cta_label}</a>
        </td></tr>
      </table>
    </td></tr>
    <tr><td align="center" style="padding:22px 10px 0;font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.6;color:{MUTED};">
      {escape(footer_note)}<br>Every story. One screen.
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""
