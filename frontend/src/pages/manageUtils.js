export function toPayload(form) {
  return {
    title: form.title.trim(),
    authors: form.authors.split(',').map((a) => a.trim()).filter(Boolean),
    abstract: form.abstract.trim() || null,
    year: form.year ? Number(form.year) : null,
    subject: form.subject.trim() || null,
    type: form.type,
    identifier: form.identifier.trim() || null,
    department: form.department.trim() || null,
    total_copies: form.total_copies === '' || form.total_copies === undefined ? 1 : Math.max(0, Number(form.total_copies)),
  }
}

export function fromResource(r) {
  return {
    title: r.title, authors: (r.authors || []).join(', '), abstract: r.abstract || '', year: r.year ?? '',
    subject: r.subject || '', type: r.type, identifier: r.identifier || '', department: r.department || '',
    total_copies: r.total_copies ?? 1,
  }
}
