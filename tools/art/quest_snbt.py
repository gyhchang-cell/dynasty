"""Tiny structural reader for generated FTB lists (not a permissive SNBT parser).

Keeps quest_links and images out of the quest task graph. Quoted braces/escapes in
descriptions and commands must not be interpreted as structural punctuation.
"""
import re


def normalize_legacy_xp_rewards(text):
    """FTB Quests 2001.4.22 reads XPReward.xp, while kill tasks still read value.

    Correct only the field name inside the same XP reward compound. Keep every
    identity, amount, ownership flag, command and immutable legacy snapshot.
    """
    for block in list_compounds("\trewards: " + text, "rewards"):
        corrected = re.sub(r'(\btype:\s*"xp"[^{}]*?)\bvalue:', r'\1xp:', block)
        if corrected != block:
            text = text.replace(block, corrected, 1)
    return text


def list_compounds(text, field):
    match=re.search(r"^\t"+re.escape(field)+r":\s*\[",text,re.M)
    if not match:
        return []
    depth,quote,escaped,start=1,False,False,None
    objects=[]
    for i in range(match.end(),len(text)):
        ch=text[i]
        if quote:
            if escaped: escaped=False
            elif ch=="\\": escaped=True
            elif ch=='"': quote=False
            continue
        if ch=='"': quote=True
        elif ch in "[{":
            if ch=="{" and depth==1: start=i
            depth+=1
        elif ch in "]}":
            depth-=1
            if ch=="}" and depth==1 and start is not None:
                objects.append(text[start:i+1]);start=None
            if depth==0:
                return objects
    raise ValueError("Unclosed generated list: "+field)


def object_id(block):
    match=re.search(r'\bid:\s*"([0-9a-fA-F]{16})"',block)
    return match[1] if match else None


def inline_fields(compound):
    """Read the outer fields of a comma-delimited generated task or item stack."""
    if not (compound.startswith("{") and compound.endswith("}")):
        raise ValueError("Expected an inline FTB compound")
    fields = {}
    start = 1
    depth = 0
    quoted = escaped = False
    for index, char in enumerate(compound[1:], 1):
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
        elif depth and char in "]}":
            depth -= 1
        elif not depth and char in ",}":
            field = compound[start:index].strip()
            if field:
                key, value = field.split(":", 1)
                fields[key.strip()] = value.strip()
            start = index + 1
    if quoted or depth or start != len(compound):
        raise ValueError("Malformed inline FTB compound")
    return fields
