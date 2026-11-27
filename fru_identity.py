"""Read coherent system product identity without borrowing accessory FRU fields."""
import re

DEVICE = re.compile(r'^\s*FRU Device Description[ \t]*:[ \t]*(.*)$', re.I | re.M)
LABELS = {
    'sn': ('Product Serial Number', 'Product Serial'),
    'model': ('Product Name', 'Product Product Name'),
    'vendor': ('Product Manufacturer',),
}

def product_fields(text):
    # Some BMC snapshots use LF/CR or mixed line separators.
    text = "\n".join(text.splitlines())
    def record(block):
        fields = {}
        for key, labels in LABELS.items():
            alternatives = '|'.join(re.escape(label) for label in labels)
            values = re.findall(r'^[ \t]*(?:' + alternatives + r')[ \t]*:[ \t]*([^\r\n]*)',
                                block, re.M | re.I)
            unique = set(v.strip() for v in values if v.strip())
            fields[key] = unique.pop() if len(unique) == 1 else ''
        return fields

    matches = list(DEVICE.finditer(text))
    if not matches:
        return record(text)
    candidates = []
    for i, match in enumerate(matches):
        name = match[1]
        if re.search(r'\b(?:power supply|psu\d*|fan\d*|riser|backplane|disk|drive|dimm|nic)\b', name, re.I):
            continue
        if re.search(r'\b(?:system|chassis)\b', name, re.I):
            rank = 3
        elif re.search(r'\b(?:mainboard|motherboard|baseboard)\b', name, re.I):
            rank = 2
        elif re.search(r'\bbuilt[ -]?in\b', name, re.I) and re.search(r'\b(?:FRUID|ID)\s*0\b', name, re.I):
            rank = 1
        else:
            continue
        end = matches[i+1].start() if i+1 < len(matches) else len(text)
        values = record(text[match.end():end])
        if any(values.values()):
            candidates.append((rank, values))
    if not candidates:
        return {k:'' for k in LABELS}
    rank = max(r for r,_ in candidates)
    selected = [v for r,v in candidates if r == rank]
    return {k: selected[0][k] if all(v[k] == selected[0][k] for v in selected) else ''
            for k in LABELS}
