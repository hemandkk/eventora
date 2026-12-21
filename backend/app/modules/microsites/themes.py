GLOBAL_THEMES: list[dict] = [
    {
        "code": "atelier",
        "name": "Atelier",
        "description": "Editorial cream layout for conferences and leadership summits.",
        "layout": {
            "primary_color": "#1B3A4B",
            "secondary_color": "#C4A46B",
            "accent_color": "#E8D7B0",
            "background_color": "#F7F1E8",
            "text_color": "#1A1714",
            "heading_font": "Fraunces",
            "body_font": "Source Sans 3",
            "hero_style": "editorial",
        },
    },
    {
        "code": "nocturne",
        "name": "Nocturne",
        "description": "Dark gala theme with gold accents for evening events.",
        "layout": {
            "primary_color": "#F3E6C8",
            "secondary_color": "#C9A227",
            "accent_color": "#8C6A2F",
            "background_color": "#121014",
            "text_color": "#F6F0E6",
            "heading_font": "Fraunces",
            "body_font": "Source Sans 3",
            "hero_style": "gala",
        },
    },
    {
        "code": "harbor",
        "name": "Harbor",
        "description": "Coastal conference theme with open space and teal highlights.",
        "layout": {
            "primary_color": "#0F4C5C",
            "secondary_color": "#E36414",
            "accent_color": "#9FD3C7",
            "background_color": "#F4FBFA",
            "text_color": "#13343B",
            "heading_font": "Fraunces",
            "body_font": "Source Sans 3",
            "hero_style": "coastal",
        },
    },
    {
        "code": "pulse",
        "name": "Pulse",
        "description": "High-contrast festival theme for launches and public programs.",
        "layout": {
            "primary_color": "#111111",
            "secondary_color": "#FF4D2E",
            "accent_color": "#F4C95D",
            "background_color": "#FFF8F1",
            "text_color": "#171717",
            "heading_font": "Fraunces",
            "body_font": "Source Sans 3",
            "hero_style": "festival",
        },
    },
]

SECTION_TYPES = [
    "hero",
    "about",
    "highlights",
    "speakers",
    "agenda",
    "sponsors",
    "partners",
    "registration",
    "venue",
    "gallery",
    "faqs",
    "contact",
    "footer",
]


def default_section_content(section_type: str, event_title: str, venue: str | None, location: str | None) -> dict:
    defaults = {
        "hero": {
            "eyebrow": "Eventora",
            "headline": event_title,
            "subheadline": "Join us for a carefully hosted program.",
            "cta_label": "Register",
            "cta_href": "#registration",
        },
        "about": {
            "title": "About this event",
            "body": "Share the purpose, audience, and experience of this event.",
        },
        "highlights": {
            "title": "Highlights",
            "items": [
                {"title": "Program", "body": "A focused agenda designed for this audience."},
                {"title": "People", "body": "Speakers, hosts, and guests in one place."},
                {"title": "Experience", "body": "Clear arrival, sessions, and hospitality details."},
            ],
        },
        "speakers": {"title": "Speakers", "items": []},
        "agenda": {"title": "Agenda", "items": []},
        "sponsors": {"title": "Sponsors", "items": []},
        "partners": {"title": "Partners", "items": []},
        "registration": {
            "title": "Registration",
            "body": "Register online, add companions, and receive an individual attendee identity.",
        },
        "venue": {
            "title": "Venue",
            "name": venue or "",
            "address": location or "",
            "map_url": "",
        },
        "gallery": {"title": "Gallery", "images": []},
        "faqs": {"title": "FAQs", "items": []},
        "contact": {"title": "Contact", "email": "", "phone": "", "body": ""},
        "footer": {"text": f"{event_title} · Hosted with Eventora"},
    }
    return defaults.get(section_type, {"title": section_type.title()})
