from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.core import bangla
from apps.core.icons import render_icon

register = template.Library()


@register.filter
def bn(value):
    """Bangla digits."""
    if value is None:
        return ""
    return bangla.bn_digits(value)


@register.filter
def bn_num(value):
    return bangla.bn_number(value)


@register.filter
def bn_date(value):
    return bangla.bn_date(value)


@register.filter
def bn_date_plain(value):
    return bangla.bn_date(value, weekday=False)


@register.filter
def bn_date_short(value):
    return bangla.bn_date_short(value)


@register.filter
def bn_time(value):
    return bangla.bn_time(value)


@register.filter
def bn_weekday_short(value):
    if not value:
        return ""
    return bangla.WEEKDAYS_SHORT[bangla._local(value).weekday()]


@register.filter
def bn_day(value):
    if not value:
        return ""
    return bangla.bn_digits(bangla._local(value).day)


@register.filter
def bn_month_short(value):
    if not value:
        return ""
    return bangla.MONTHS_SHORT[bangla._local(value).month - 1]


@register.filter
def bangabda(value):
    if not value:
        return ""
    return bangla.bangabda_text(value)


@register.simple_tag
def time_range(start, end):
    return bangla.bn_time_range(start, end)


@register.simple_tag
def icon(name, size=20, label=""):
    return mark_safe(render_icon(name, size=size, label=label))


@register.simple_tag
def avatar(user, size=None, brand=False):
    """A round avatar: the member's Commons photo, cropped to their chosen spot, or their initials."""
    classes = "ak-avatar" + (" ak-avatar--brand" if brand else "")
    box = f"width:{int(size)}px;height:{int(size)}px" if size else ""
    if getattr(user, "avatar_url", ""):
        from apps.accounts.commons import crop_box

        c = crop_box(user.avatar_ratio, user.avatar_x, user.avatar_y, user.avatar_zoom)
        place = f"width:{c['width']:.2f}%;height:{c['height']:.2f}%;left:{c['left']:.2f}%;top:{c['top']:.2f}%"
        return format_html(
            '<span class="{} ak-avatar--photo" style="{}" data-initials="{}"><img src="{}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" style="{}"></span>',
            classes, box, user.initials, user.avatar_url, place,
        )
    return format_html('<span class="{}" style="{}">{}</span>', classes, box, user.initials)


@register.simple_tag
def avatar_place(user):
    from apps.accounts.commons import crop_box

    c = crop_box(user.avatar_ratio, user.avatar_x, user.avatar_y, user.avatar_zoom)
    return f"width:{c['width']:.2f}%;height:{c['height']:.2f}%;left:{c['left']:.2f}%;top:{c['top']:.2f}%"


@register.filter
def widget_type(bound_field):
    return getattr(bound_field, "widget_type", "")


@register.filter
def add_attrs(bound_field, css_class):
    attrs = dict(bound_field.field.widget.attrs)
    attrs["class"] = (attrs.get("class", "") + " " + css_class).strip()
    if bound_field.errors:
        attrs["aria-invalid"] = "true"
    return bound_field.as_widget(attrs=attrs)


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def wiki_url(title):
    from apps.wikisync.api import article_url

    return article_url(title) if title else ""
