// Links from the database (news feeds, admin input) are rendered as <a href>.
// React does not block "javascript:" URLs, so only absolute http(s) links pass.
export function safeHref(url, fallback = '#') {
    try {
        const parsed = new URL(String(url || '').trim())
        return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : fallback
    } catch {
        return fallback
    }
}
