"""Read the JVM declarations needed for the Forge release subscriber check."""

import struct


class Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def take(self, size):
        end = self.offset + size
        if end > len(self.data):
            raise ValueError('Truncated class data')
        value = self.data[self.offset:end]
        self.offset = end
        return value

    def integer(self, size):
        return int.from_bytes(self.take(size), 'big')

    def u1(self):
        return self.integer(1)

    def u2(self):
        return self.integer(2)

    def u4(self):
        return self.integer(4)


def class_metadata(data):
    reader = Reader(data)
    if reader.u4() != 0xcafebabe:
        raise ValueError('Invalid class signature')
    reader.u2()
    major = reader.u2()
    constants = [None]
    length = reader.u2()
    while len(constants) < length:
        tag = reader.u1()
        if tag == 1:
            value = reader.take(reader.u2()).decode('utf-8', errors='replace')
        elif tag in (3, 4, 5, 6):
            value = reader.take(8 if tag in (5, 6) else 4)
        elif tag in (7, 8, 16, 19, 20):
            value = reader.u2()
        elif tag in (9, 10, 11, 12, 17, 18):
            value = (reader.u2(), reader.u2())
        elif tag == 15:
            value = (reader.u1(), reader.u2())
        else:
            raise ValueError(f'Unknown constant tag {tag}')
        constants.append((tag, value))
        if tag in (5, 6):
            constants.append(None)
    if len(constants) != length:
        raise ValueError('Invalid constant pool length')

    def constant(index, kind):
        if index <= 0 or index >= len(constants) or constants[index] is None or constants[index][0] != kind:
            raise ValueError(f'Invalid constant index {index}, expected type {kind}')
        return constants[index][1]

    def utf(index):
        return constant(index, 1)

    def annotation(section):
        key = utf(section.u2())
        pairs = [(utf(section.u2()), element(section)) for _ in range(section.u2())]
        if len(dict(pairs)) != len(pairs):
            raise ValueError('Duplicate annotation parameter')
        return key, dict(pairs)

    def element(section):
        tag = chr(section.u1())
        if tag in ('s', 'c'):
            return utf(section.u2())
        if tag == 'e':
            return utf(section.u2()), utf(section.u2())
        if tag == '@':
            return annotation(section)
        if tag == '[':
            return tuple(element(section) for _ in range(section.u2()))
        numeric = {'B': (3, '>i'), 'C': (3, '>i'), 'I': (3, '>i'), 'S': (3, '>i'), 'Z': (3, '>i'),
                   'F': (4, '>f'), 'J': (5, '>q'), 'D': (6, '>d')}
        if tag not in numeric:
            raise ValueError(f'Unknown annotation value type {tag}')
        kind, format_string = numeric[tag]
        return struct.unpack(format_string, constant(section.u2(), kind))[0]

    def attributes():
        names = set()
        annotations = {}
        for _ in range(reader.u2()):
            name = utf(reader.u2())
            payload = reader.take(reader.u4())
            if name == 'RuntimeVisibleAnnotations':
                if name in names:
                    raise ValueError('Duplicate runtime annotation attribute')
                section = Reader(payload)
                rows = [annotation(section) for _ in range(section.u2())]
                annotations = dict(rows)
                if len(annotations) != len(rows) or section.offset != len(payload):
                    raise ValueError('Invalid runtime annotation attribute')
            names.add(name)
        return names, annotations

    access = reader.u2()
    name = utf(constant(reader.u2(), 7))
    reader.u2()  # superclass
    reader.take(2 * reader.u2())
    for _ in range(reader.u2()):
        reader.take(6)
        attributes()
    methods = {}
    for _ in range(reader.u2()):
        flags, method, descriptor = reader.u2(), utf(reader.u2()), utf(reader.u2())
        names, visible = attributes()
        signature = method, descriptor
        if signature in methods:
            raise ValueError(f'Duplicate method declaration: {signature}')
        methods[signature] = {'access': flags, 'annotations': visible, 'has_code': 'Code' in names}
    _, visible = attributes()
    if reader.offset != len(data):
        raise ValueError('Trailing class data')

    references = set()
    for entry in constants:
        if entry is None or entry[0] not in (10, 11):
            continue
        owner, signature = entry[1]
        method, descriptor = constant(signature, 12)
        references.add((utf(constant(owner, 7)), utf(method), utf(descriptor)))
    strings = {entry[1] for entry in constants if entry is not None and entry[0] == 1}
    return {'name': name, 'major': major, 'access': access, 'annotations': visible,
            'methods': methods, 'method_refs': references, 'strings': strings}
