"""
Static Deobfuscator for WeAreDevs Obfuscator v1.0.0
Pure Python static analysis (no Lua execution).
"""

import re
import math
from typing import Dict, List, Optional, Tuple, Any


def _parse_lua_string_list(s: str) -> List[str]:
    res = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == '"':
            i += 1
            buf = []
            while i < n and s[i] != '"':
                if s[i] == '\\' and i + 1 < n:
                    nxt = s[i + 1]
                    if nxt == 'n': buf.append('\n')
                    elif nxt == 't': buf.append('\t')
                    elif nxt == 'r': buf.append('\r')
                    elif nxt == '\\': buf.append('\\')
                    elif nxt == '"': buf.append('"')
                    elif nxt == "'": buf.append("'")
                    else: buf.append(nxt)
                    i += 2
                else:
                    buf.append(s[i])
                    i += 1
            res.append(''.join(buf))
            i += 1
        else:
            i += 1
    return res


def _eval_arith(expr: str) -> float:
    expr = expr.replace('+-', '-').replace('--', '+').replace('^', '**')
    return eval(expr, {"__builtins__": None}, {})



def _extract_brace_table(src: str, brace_pos: int) -> Tuple[str, int]:
    """Extracts content inside {...} starting at brace_pos, respecting Lua string literals."""
    i = brace_pos + 1
    n = len(src)
    depth = 1
    while i < n and depth > 0:
        c = src[i]
        if c in ('"', "'"):
            q = c
            i += 1
            while i < n:
                if src[i] == '\\':
                    i += 2
                elif src[i] == q:
                    i += 1
                    break
                else:
                    i += 1
        elif c == '{':
            depth += 1
            i += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[brace_pos + 1:i], i + 1
            i += 1
        else:
            i += 1
    return src[brace_pos + 1:], n

def _parse_char_map(raw: str) -> Dict[str, int]:
    d: Dict[str, int] = {}
    pos = 0
    while pos < len(raw):
        if raw[pos] in ',; ':
            pos += 1
            continue
        if raw[pos] == '[':
            end_q = raw.find('"]', pos + 2)
            while end_q != -1 and raw[end_q - 1] == '\\' and (end_q < 2 or raw[end_q - 2] != '\\'):
                end_q = raw.find('"]', end_q + 2)
            if end_q == -1:
                break
            key = raw[pos + 2:end_q]
            if key == r'\"': key = '"'
            elif key == r"\'": key = "'"
            elif key == r'\\': key = '\\'
            eq = raw.find('=', end_q)
            pos = eq + 1
        else:
            eq = raw.find('=', pos)
            if eq == -1:
                break
            key = raw[pos:eq].strip()
            pos = eq + 1
        nxt_c = raw.find(',', pos)
        nxt_s = raw.find(';', pos)
        if nxt_c == -1: nxt_c = len(raw)
        if nxt_s == -1: nxt_s = len(raw)
        nxt = min(nxt_c, nxt_s)
        val_expr = raw[pos:nxt].strip()
        d[key] = int(_eval_arith(val_expr))
        pos = nxt + 1
    return d


def _decode_k_table(K: List[str], b64_map: Dict[str, int], b85_map: Dict[str, int]) -> List[str]:
    out_k = list(K)
    for idx in range(len(out_k)):
        M = out_k[idx]
        if not M:
            continue
        prefix = M[0]
        if prefix == 'Z':
            M = M[1:]
            out = bytearray()
            V = 0
            F = 0
            s = 0
            while V < len(M):
                ch = M[V]
                if ch in b64_map:
                    H = b64_map[ch]
                    F += H * (64 ** (3 - s))
                    s += 1
                    if s == 4:
                        s = 0
                        out.append((F // 65536) & 0xFF)
                        out.append(((F % 65536) // 256) & 0xFF)
                        out.append((F % 256) & 0xFF)
                        F = 0
                elif ch == '=':
                    out.append((F // 65536) & 0xFF)
                    if V + 1 >= len(M) or M[V + 1] != '=':
                        out.append(((F % 65536) // 256) & 0xFF)
                    break
                V += 1
            out_k[idx] = out.decode('latin1')
        elif prefix == 'K':
            M = M[1:]
            out = bytearray()
            V = 0
            S_len = len(M)
            while V < S_len:
                rem = S_len - V
                H = 5 if rem >= 5 else rem
                y_val = 0
                u_ok = H > 1
                for k in range(5):
                    if k < H:
                        ch = M[V + k]
                        if ch not in b85_map:
                            u_ok = False
                            break
                        s_val = b85_map[ch]
                    else:
                        s_val = 84
                    y_val = y_val * 85 + s_val
                if u_ok:
                    b1 = (y_val // 16777216) % 256
                    b2 = (y_val // 65536) % 256
                    b3 = (y_val // 256) % 256
                    b4 = y_val % 256
                    if H == 5: out.extend([b1, b2, b3, b4])
                    elif H == 4: out.extend([b1, b2, b3])
                    elif H == 3: out.extend([b1, b2])
                    elif H == 2: out.append(b1)
                V += H
            out_k[idx] = out.decode('latin1')
    return out_k


def _fold_exprs(code: str) -> str:
    for _ in range(12):
        changed = False

        def repl_neg_neg(m):
            nonlocal changed
            changed = True
            return '+' + m.group(1)

        code = re.sub(r'-\(-(\d+(?:\.\d+)?(?:e[+-]\d+)?)\)', repl_neg_neg, code)

        def repl_paren(m):
            nonlocal changed
            changed = True
            return m.group(1)

        code = re.sub(r'(?<=[+*/%^(=,;\[])\((-?\d+(?:\.\d+)?(?:e[+-]\d+)?)\)', repl_paren, code)

        full_arith = re.compile(
            r'(?:(?<=[=,;(\[{<>~])|(?<=\band )|(?<=\bor )|(?<=\breturn ))'
            r'(-?\s*(?:\d+(?:\.\d+)?(?:e[+-]\d+)?|\.\d+)(?:\s*(?:[+\-*/%^]|\+-)\s*-?\s*(?:\d+(?:\.\d+)?(?:e[+-]\d+)?|\.\d+))+)'
            r'(?=[,;)\]}\s<>~=A-Za-z_])'
        )

        def eval_full(m):
            nonlocal changed
            expr = m.group(1)
            py_expr = expr.replace('^', '**').replace('+-', '-')
            try:
                val = eval(py_expr, {"__builtins__": None}, {})
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                changed = True
                return str(val) + (' ' if m.end() < len(code) and (code[m.end()].isalpha() or code[m.end()] == '_') else '')
            except Exception:
                return m.group(0)

        code = full_arith.sub(eval_full, code)
        if not changed:
            break
    code = re.sub(r'(\d)(then|or|and|do|else|elseif|end)\b', r'\1 \2', code)
    return code


def _tokenize_lua(code: str) -> List[Tuple[str, str]]:
    toks = []
    i = 0
    n = len(code)
    kws = {'if', 'then', 'else', 'elseif', 'end', 'while', 'do', 'for', 'in', 'repeat', 'until',
           'function', 'local', 'return', 'break', 'and', 'or', 'not', 'true', 'false', 'nil'}
    while i < n:
        c = code[i]
        if c in ' \t\r\n':
            i += 1
            continue
        if c in ("'", '"'):
            q = c
            j = i + 1
            while j < n:
                if code[j] == '\\':
                    j += 2
                elif code[j] == q:
                    j += 1
                    break
                else:
                    j += 1
            toks.append(('STR', code[i:j]))
            i = j
            continue
        if c == '-' and i + 1 < n and code[i + 1] == '-':
            j = code.find('\n', i)
            i = n if j == -1 else j + 1
            continue
        if c.isdigit() or (c == '.' and i + 1 < n and code[i + 1].isdigit()):
            m = re.match(r'(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)', code[i:])
            toks.append(('NUM', m.group(0)))
            i += len(m.group(0))
            continue
        if c.isalpha() or c == '_':
            m = re.match(r'[A-Za-z_]\w*', code[i:])
            w = m.group(0)
            toks.append(('KW' if w in kws else 'ID', w))
            i += len(w)
            continue
        if code[i:i + 2] in ('==', '~=', '<=', '>=', '..'):
            toks.append(('OP', code[i:i + 2]))
            i += 2
            continue
        toks.append(('OP', c))
        i += 1
    return toks


def _format_toks(toks: List[Tuple[str, str]]) -> str:
    out = []
    for i, (tp, val) in enumerate(toks):
        if i > 0:
            prev_tp, prev_val = toks[i - 1]
            if prev_tp in ('ID', 'NUM', 'KW') and tp in ('ID', 'NUM', 'KW'):
                out.append(' ')
            elif prev_val == ',':
                out.append(' ')
            elif prev_tp == 'KW' and prev_val in ('and', 'or', 'not'):
                out.append(' ')
            elif tp == 'KW' and val in ('and', 'or'):
                out.append(' ')
        out.append(val)
    return ''.join(out)


def _split_statements(toks: List[Tuple[str, str]]) -> List[List[Tuple[str, str]]]:
    stmts = []
    cur = []
    depth = 0
    for i, (tp, val) in enumerate(toks):
        if val in ('(', '{', '['):
            depth += 1
        elif val in (')', '}', ']'):
            depth -= 1
            cur.append((tp, val))
            continue
        if depth == 0 and val == ';':
            if cur:
                stmts.append(cur)
                cur = []
            continue
        if depth == 0 and cur:
            if val == '=':
                cur.append((tp, val))
                continue
            prev_tp, prev_val = cur[-1]
            if prev_val in ('=', ',', '+', '-', '*', '/', '%', '^', '<', '>', '<=', '>=', '==', '~=', '..', '.', ':', '(', '{', '['):
                cur.append((tp, val))
                continue
            if prev_tp == 'KW' and prev_val in ('and', 'or', 'not', 'return', 'local'):
                cur.append((tp, val))
                continue
            if val in ('+', '-', '*', '/', '%', '^', '<', '>', '<=', '>=', '==', '~=', '..', '.', ':', '(', '{', '[', ','):
                cur.append((tp, val))
                continue
            if tp == 'KW' and val in ('and', 'or'):
                cur.append((tp, val))
                continue
            if val == 'not' and cur[-1][1] in ('=', ','):
                cur.append((tp, val))
                continue
            stmts.append(cur)
            cur = [(tp, val)]
            continue
        cur.append((tp, val))
    if cur:
        stmts.append(cur)
    return stmts


def _parse_assign(stmt: List[Tuple[str, str]]):
    depth = 0
    eq_idx = -1
    for i, (tp, val) in enumerate(stmt):
        if val in ('(', '{', '['): depth += 1
        elif val in (')', '}', ']'): depth -= 1
        elif depth == 0 and val == '=':
            eq_idx = i
            break
    if eq_idx == -1:
        return None
    lhs_toks = stmt[:eq_idx]
    rhs_toks = stmt[eq_idx + 1:]

    def split_comma(tlist):
        parts = []
        cur = []
        d = 0
        for tp, val in tlist:
            if val in ('(', '{', '['): d += 1
            elif val in (')', '}', ']'): d -= 1
            if d == 0 and val == ',':
                parts.append(cur)
                cur = []
            else:
                cur.append((tp, val))
        if cur:
            parts.append(cur)
        return parts

    lhs = [''.join(t[1] for t in p) for p in split_comma(lhs_toks)]
    rhs = split_comma(rhs_toks)
    return lhs, rhs


def _decrypt_str(raw_s: str, seed: int, lcg_mul: int = 213, lcg_inc: int = 27552854471197,
                 lcg2_mul: int = 201, init_t: int = 204) -> str:
    h2 = seed % (2 ** 45)
    h3 = (seed % 255) + 2
    T = init_t
    buf: List[int] = []
    out = []
    for ch in raw_s:
        A = ord(ch)
        if not buf:
            h2 = (h2 * lcg_mul + lcg_inc) % (2 ** 45)
            while True:
                h3 = (h3 * lcg2_mul) % 257
                if h3 != 1:
                    break
            u = h3 % 32
            V = 13 - (h3 - u) // 32
            s_val = (h2 // (2 ** V)) % (2 ** 32)
            r = ((s_val >> u) | (s_val << (32 - u))) & 0xFFFFFFFF
            for _ in range(4):
                buf.append(r & 0xFF)
                r >>= 8
        D = buf.pop()
        f = (D + A + T) % 256
        T = f
        out.append(chr(f))
    return ''.join(out)


def deobfuscate_wearedevs(src: str) -> Dict[str, Any]:
    """Deobfuscates a WeAreDevs Obfuscator v1.0.0 Lua script statically."""
    if not src or not src.strip():
        return {"success": False, "error": "Empty script provided."}

    m_k = re.search(r'local\s+K\s*=\s*\{([^}]+)\}', src)
    if not m_k:
        return {
            "success": False,
            "error": "Not a recognized WeAreDevs v1.0.0 script (missing constant table `local K={...}`)."
        }

    try:
        K_raw = _parse_lua_string_list(m_k.group(1))
        if not K_raw:
            return {"success": False, "error": "Constant table K is empty."}

        # Extract shuffle pairs
        m_shuf = re.search(r'for\s+\w+,\s*\w+\s+in\s+ipairs\(\{(.*?)\}\)do', src)
        if m_shuf:
            pairs_raw = re.findall(r'\{([^}]+)\}', m_shuf.group(1))
            for pr in pairs_raw:
                sep = ';' if ';' in pr else ','
                parts = pr.split(sep)
                if len(parts) == 2:
                    a = int(_eval_arith(parts[0]))
                    b = int(_eval_arith(parts[1]))
                    while a < b:
                        if 1 <= a <= len(K_raw) and 1 <= b <= len(K_raw):
                            K_raw[a - 1], K_raw[b - 1] = K_raw[b - 1], K_raw[a - 1]
                        a += 1
                        b -= 1

        # Extract S(x) offset
        s_offset = 0
        m_off = re.search(r'return\s+K\[\w+\s*([+-])\s*([^\]]+)\]', src)
        if m_off:
            sign = 1 if m_off.group(1) == '+' else -1
            s_offset = sign * int(_eval_arith(m_off.group(2)))

        # Extract j and m char maps (85-char Base85 and 64-char Base64)
        b64_map: Dict[str, int] = {}
        b85_map: Dict[str, int] = {}
        for m_tbl in re.finditer(r'\blocal\s+\w+\s*=\s*\{', src[:30000]):
            raw_m, _ = _extract_brace_table(src, m_tbl.end() - 1)
            if '=' in raw_m and not raw_m.lstrip().startswith('"'):
                try:
                    parsed = _parse_char_map(raw_m)
                    if len(parsed) == 64:
                        b64_map = parsed
                    elif len(parsed) == 85:
                        b85_map = parsed
                except Exception:
                    pass

        K = _decode_k_table(K_raw, b64_map, b85_map)

        # Find body start (after `return(function(...)`)
        m_body = re.search(r'return\s*\(\s*function\s*\([^)]*\)', src)
        body = src[m_body.start():] if m_body else src
        folded = _fold_exprs(body)

        def repl_S(m):
            idx = int(m.group(1)) + s_offset
            if 1 <= idx <= len(K):
                val = K[idx - 1]
                if all(32 <= ord(c) < 127 for c in val):
                    return repr(val)
                return f'K[{idx}]'
            return m.group(0)

        folded = re.sub(r'\bS\((-?\d+)\)', repl_S, folded)

        # Extract dispatcher loop `while O do ... end`
        # Find the main while loop in the folded body
        m_while = re.search(r'\bwhile\s+([A-Za-z_]\w*)\s+do\b', folded)
        if not m_while:
            return {"success": False, "error": "Could not locate WeAreDevs CFG dispatcher loop."}

        state_var = m_while.group(1)
        toks = _tokenize_lua(folded[m_while.start():])

        # Find matching `end` for the outer `while`
        depth = 0
        while_end_tok = len(toks)
        for idx, (tp, val) in enumerate(toks):
            if tp == 'KW' and val in ('while', 'for', 'if', 'function'):
                depth += 1
            elif tp == 'KW' and val == 'repeat':
                depth += 1
            elif tp == 'KW' and val in ('end', 'until'):
                depth -= 1
                if depth == 0:
                    while_end_tok = idx + 1
                    break

        disp_toks = toks[3:while_end_tok - 1]  # inside `while state_var do ... end`

        # Parse dispatcher if/elseif tree into leaves (basic blocks)
        leaves: List[Tuple[List[str], List[Tuple[str, str]]]] = []

        def parse_disp(t_slice, cond_path):
            if not t_slice:
                return
            if t_slice[0] == ('KW', 'if'):
                # Split top-level if / elseif / else / end
                i = 0
                d = 0
                branches = []
                cur_cond = None
                cur_body_start = None
                mode = 'if'
                while i < len(t_slice):
                    tp, val = t_slice[i]
                    if tp == 'KW' and val in ('if', 'while', 'for', 'function', 'repeat'):
                        if d == 0 and val == 'if' and i == 0:
                            mode = 'cond'
                            cond_start = i + 1
                        d += 1
                    elif tp == 'KW' and val == 'then' and d == 1 and mode == 'cond':
                        cur_cond = _format_toks(t_slice[cond_start:i])
                        cur_body_start = i + 1
                        mode = 'body'
                    elif tp == 'KW' and val == 'elseif' and d == 1 and mode == 'body':
                        branches.append((cur_cond, t_slice[cur_body_start:i]))
                        mode = 'cond'
                        cond_start = i + 1
                    elif tp == 'KW' and val == 'else' and d == 1 and mode == 'body':
                        branches.append((cur_cond, t_slice[cur_body_start:i]))
                        cur_cond = None
                        cur_body_start = i + 1
                        mode = 'else'
                    elif tp == 'KW' and val in ('end', 'until'):
                        d -= 1
                        if d == 0:
                            branches.append((cur_cond, t_slice[cur_body_start:i]))
                            break
                    i += 1
                neg_preds = []
                for c_str, b_toks in branches:
                    if c_str is not None:
                        parse_disp(b_toks, cond_path + neg_preds + [c_str])
                        neg_preds.append(f"not ({c_str})")
                    else:
                        parse_disp(b_toks, cond_path + neg_preds)
            else:
                leaves.append((cond_path, t_slice))

        parse_disp(disp_toks, [])
        if not leaves:
            return {"success": False, "error": "Failed to extract basic blocks from dispatcher."}

        # Extract LCG constants from folded code if present, else defaults
        lcg_mul, lcg_inc, lcg2_mul, init_t = 213, 27552854471197, 201, 204
        m_lcg = re.search(r'(\w+)\s*=\s*\(\s*\1\s*\*\s*(\d+)\s*\+\s*(\d+)\s*\)\s*%\s*35184372088832', folded)
        if m_lcg:
            lcg_mul = int(m_lcg.group(2))
            lcg_inc = int(m_lcg.group(3))
        m_lcg2 = re.search(r'(\w+)\s*=\s*\(\s*\1\s*\*\s*(\d+)\s*\)\s*%\s*257', folded)
        if m_lcg2:
            lcg2_mul = int(m_lcg2.group(2))

        # Helper to map a numeric state ID to a leaf index
        def eval_cond(cond_str: str, state_val: int) -> bool:
            expr = cond_str.replace('~=', '!=')
            return bool(eval(expr, {"__builtins__": None}, {state_var: state_val}))

        def find_block(state_val: int) -> Optional[int]:
            for idx, (cpath, _) in enumerate(leaves):
                if all(eval_cond(c, state_val) for c in cpath):
                    return idx
            return None

        # Extract closures & CFG edges
        closures: List[Tuple[str, str, str]] = []
        seen_cls = set()
        for m_cl in re.finditer(r'\b([A-Za-z_]\w*)\((\d{3,}),\s*(\{[^}]*\})\)', folded):
            key = (m_cl.group(1), m_cl.group(2))
            if key not in seen_cls:
                if find_block(int(m_cl.group(2))) is not None:
                    seen_cls.add(key)
                    closures.append((m_cl.group(1), m_cl.group(2), m_cl.group(3)))

        # Find main entry state (in folded code, usually at the end after dispatcher)
        m_entry = re.findall(r'\b([A-Za-z_]\w*)\((\d{3,}),\s*\{\s*\}\)', folded)
        main_entry_id = m_entry[-1][1] if m_entry else (closures[-1][1] if closures else None)

        # Build edges for each block
        edges: Dict[int, Tuple] = {}
        for b_idx, (_, b_toks) in enumerate(leaves):
            stmts = _split_statements(b_toks)
            last_o = None
            prev_o = None
            var_vals: Dict[str, int] = {}
            for st in stmts:
                pa = _parse_assign(st)
                if pa:
                    lhs, rhs = pa
                    for lv, rv in zip(lhs, rhs):
                        if lv == state_var:
                            prev_o = last_o
                            last_o = rv
                        elif len(rv) == 1 and rv[0][0] == 'NUM':
                            try:
                                var_vals[lv] = int(float(rv[0][1]))
                            except Exception:
                                pass
                        elif len(rv) == 1 and rv[0][0] == 'ID' and rv[0][1] in var_vals:
                            var_vals[lv] = var_vals[rv[0][1]]
            if last_o is None:
                edges[b_idx] = ('RET', [])
            elif len(last_o) == 4 and last_o[0] == ('ID', 'K') and last_o[1] == ('OP', '[') and last_o[2][0] == 'STR':
                edges[b_idx] = ('RET', [])
            elif len(last_o) == 1 and last_o[0][0] == 'NUM':
                tgt = find_block(int(float(last_o[0][1])))
                edges[b_idx] = ('JMP', [tgt] if tgt is not None else [])
            elif ('KW', 'and') in last_o and ('KW', 'or') in last_o:
                ai = last_o.index(('KW', 'and'))
                oi = last_o.index(('KW', 'or'))
                t_tok = last_o[ai + 1:oi]
                f_tok = last_o[oi + 1:]
                s1 = int(float(t_tok[0][1])) if len(t_tok) == 1 and t_tok[0][0] == 'NUM' else var_vals.get(t_tok[0][1]) if len(t_tok) == 1 and t_tok[0][0] == 'ID' else None
                s2 = int(float(f_tok[0][1])) if len(f_tok) == 1 and f_tok[0][0] == 'NUM' else var_vals.get(f_tok[0][1]) if len(f_tok) == 1 and f_tok[0][0] == 'ID' else None
                if s1 is not None and s2 is not None:
                    b1, b2 = find_block(s1), find_block(s2)
                    edges[b_idx] = ('BR', [x for x in (b1, b2) if x is not None], last_o[:ai])
                else:
                    edges[b_idx] = ('RET', [])
            elif len(last_o) == 3 and last_o[0] == ('ID', state_var) and last_o[1] == ('KW', 'or') and last_o[2][0] == 'ID':
                v2 = var_vals.get(last_o[2][1])
                if prev_o and ('KW', 'and') in prev_o:
                    ai = prev_o.index(('KW', 'and'))
                    t_tok = prev_o[ai + 1:]
                    s1 = var_vals.get(t_tok[0][1]) if len(t_tok) == 1 and t_tok[0][0] == 'ID' else None
                    if s1 is not None and v2 is not None:
                        b1, b2 = find_block(s1), find_block(v2)
                        edges[b_idx] = ('BR', [x for x in (b1, b2) if x is not None], prev_o[:ai])
                    else:
                        edges[b_idx] = ('RET', [])
                else:
                    edges[b_idx] = ('RET', [])
            else:
                edges[b_idx] = ('RET', [])

        # Identify obfuscator internal functions (anti-tamper & string decryptor)
        obf_internals = set()
        for fn, st_str, _ in closures:
            b0 = find_block(int(st_str))
            if st_str == main_entry_id:
                for li, (_, lt) in enumerate(leaves):
                    if '__metatable' in _format_toks(lt):
                        b0 = li
                        break
            if b0 is None:
                continue
            raw_txt = _format_toks(leaves[b0][1])
            if 'Tamper Detected' in raw_txt or '35184372088832' in raw_txt or ':(%d*):' in raw_txt:
                obf_internals.add(st_str)

        strings_decrypted = 0

        def eval_const_cmp(rv):
            if len(rv) >= 3 and all(tp == 'NUM' or (tp == 'OP' and val in ('+','-','*','/','%','^','<','<=','>','>=','==','~=','(',')')) for tp, val in rv):
                s = ''.join('!=' if val == '~=' else val for _, val in rv)
                if any(op in s for op in ('<', '>', '==', '!=')):
                    try:
                        res = eval(s, {"__builtins__": {}}, {})
                        if isinstance(res, bool):
                            return [('KW', 'true' if res else 'false')]
                    except Exception:
                        pass
            return rv

        def clean_block_stmts(b_idx):
            nonlocal strings_decrypted
            stmts = _split_statements(leaves[b_idx][1])
            env: Dict[str, Any] = {}
            out_stmts = []
            for st in stmts:
                pa = _parse_assign(st)
                if not pa:
                    out_stmts.append(('RAW', _format_toks(st)))
                    continue
                lhs, rhs = pa
                new_env_updates: Dict[str, Any] = {}
                emit_pairs = []
                for lv, rv in zip(lhs, rhs):
                    new_env_updates[lv] = None
                    rv = eval_const_cmp(rv)
                    if lv == state_var and (
                        (len(rv) == 1 and rv[0][0] == 'NUM') or
                        (len(rv) == 4 and rv[0] == ('ID', 'K') and rv[1] == ('OP', '[') and rv[2][0] == 'STR') or
                        (('KW', 'and') in rv and ('KW', 'or') in rv)
                    ):
                        continue
                    if len(rv) == 4 and rv[0] == ('ID', 'K') and rv[1] == ('OP', '[') and rv[2][0] == 'NUM' and rv[3] == ('OP', ']'):
                        new_env_updates[lv] = ('K', int(rv[2][1]))
                        continue
                    if len(rv) == 1 and rv[0][0] == 'NUM' and float(rv[0][1]) > 1e8:
                        new_env_updates[lv] = ('SEED', int(float(rv[0][1])))
                        continue
                    if len(rv) == 1 and rv[0][0] == 'STR':
                        sval = rv[0][1][1:-1]
                        new_env_updates[lv] = ('STR', sval)
                        emit_pairs.append((lv, repr(sval)))
                        continue
                    if len(rv) >= 6 and rv[0][0] == 'ID' and rv[1] == ('OP', '(') and rv[-1] == ('OP', ')'):
                        inner = rv[2:-1]
                        if ('OP', ',') in inner:
                            ci = inner.index(('OP', ','))
                            a1 = ''.join(t[1] for t in inner[:ci])
                            a2 = ''.join(t[1] for t in inner[ci + 1:])
                            v1, v2 = env.get(a1), env.get(a2)
                            if v1 and v2 and v2[0] == 'SEED':
                                if v1[0] == 'K' and 1 <= v1[1] <= len(K):
                                    dec = _decrypt_str(K[v1[1] - 1], v2[1], lcg_mul, lcg_inc, lcg2_mul, init_t)
                                    new_env_updates[lv] = ('DECR_KEY', dec)
                                    strings_decrypted += 1
                                    continue
                                elif v1[0] == 'STR':
                                    dec = _decrypt_str(v1[1], v2[1], lcg_mul, lcg_inc, lcg2_mul, init_t)
                                    new_env_updates[lv] = ('DECR_KEY', dec)
                                    strings_decrypted += 1
                                    continue
                    decr_key_name = None
                    if len(rv) == 4 and rv[0][0] == 'ID' and rv[0][1] != 'K' and rv[1] == ('OP', '[') and rv[2][0] == 'ID' and rv[3] == ('OP', ']'):
                        decr_key_name = rv[2][1]
                    elif len(rv) >= 7 and rv[0] == ('ID', 'y') and rv[1] == ('OP', '[') and rv[3] == ('OP', ']') and rv[4] == ('OP', '['):
                        decr_key_name = ''.join(t[1] for t in rv[5:-1])
                    if decr_key_name is not None:
                        v = env.get(decr_key_name)
                        if v and v[0] == 'DECR_KEY':
                            dec_str = v[1]
                            try:
                                dec_utf8 = dec_str.encode('latin1').decode('utf-8')
                            except Exception:
                                dec_utf8 = dec_str
                            new_env_updates[lv] = ('STR', dec_utf8)
                            emit_pairs.append((lv, repr(dec_utf8)))
                            continue
                    if len(rv) == 4 and rv[0] == ('ID', 'K') and rv[1] == ('OP', '[') and rv[2][0] == 'ID' and rv[3] == ('OP', ']'):
                        v = env.get(rv[2][1])
                        if v and v[0] == 'STR' and re.match(r'^[A-Za-z_]\w*$', v[1]):
                            emit_pairs.append((lv, v[1]))
                            continue
                    if len(rv) == 4 and rv[0] == ('ID', 'N') and rv[1] == ('OP', '(') and rv[3] == ('OP', ')'):
                        continue
                    cleaned_rv = []
                    i = 0
                    while i < len(rv):
                        if i + 3 < len(rv) and rv[i] == ('ID', 'K') and rv[i + 1] == ('OP', '[') and rv[i + 2][0] == 'STR' and rv[i + 3] == ('OP', ']'):
                            gname = rv[i + 2][1][1:-1]
                            if re.match(r'^[A-Za-z_]\w*$', gname):
                                cleaned_rv.append(('ID', gname))
                                i += 4
                                continue
                        cleaned_rv.append(rv[i])
                        i += 1
                    emit_pairs.append((lv, _format_toks(cleaned_rv)))
                for lv, val in new_env_updates.items():
                    if val is None:
                        env.pop(lv, None)
                    else:
                        env[lv] = val
                if emit_pairs:
                    out_stmts.append(('ASSIGN', emit_pairs))
            return out_stmts

        def get_vars(expr: str) -> set:
            s = re.sub(r"'[^']*'|\"[^\"]*\"", "", expr)
            return set(re.findall(r'\b([A-Za-z_]\w*)\b', s))

        def analyze_cfg(entry_b: int):
            vis = set()
            postorder = []
            def dfs(u):
                vis.add(u)
                for v in edges[u][1]:
                    if v not in vis:
                        dfs(v)
                postorder.append(u)
            dfs(entry_b)
            rpo = list(reversed(postorder))
            nodes = set(rpo)
            preds = {u: [] for u in nodes}
            for u in nodes:
                for v in edges[u][1]:
                    if v in nodes:
                        preds[v].append(u)
            dom = {u: set(nodes) for u in nodes}
            dom[entry_b] = {entry_b}
            changed = True
            while changed:
                changed = False
                for u in rpo:
                    if u == entry_b: continue
                    new_d = set.intersection(*(dom[p] for p in preds[u])) | {u}
                    if new_d != dom[u]:
                        dom[u] = new_d
                        changed = True
            loops: Dict[int, set] = {}
            for u in nodes:
                for h in edges[u][1]:
                    if h in dom[u]:
                        lset = {h, u}
                        stack = [u] if u != h else []
                        while stack:
                            cur = stack.pop()
                            for p in preds[cur]:
                                if p not in lset and h in dom[p]:
                                    lset.add(p)
                                    stack.append(p)
                        loops.setdefault(h, set()).update(lset)
            V_EXIT = -1
            pdom = {u: set(nodes) | {V_EXIT} for u in nodes}
            pdom[V_EXIT] = {V_EXIT}
            succs_dag = {u: ([v for v in edges[u][1] if v not in dom[u]] or [V_EXIT]) for u in nodes}
            changed = True
            while changed:
                changed = False
                for u in postorder:
                    new_p = set.intersection(*(pdom[v] for v in succs_dag[u])) | {u}
                    if new_p != pdom[u]:
                        pdom[u] = new_p
                        changed = True
            ipdom = {}
            for u in nodes:
                cand = pdom[u] - {u}
                ipdom[u] = max(cand, key=lambda x: len(pdom[x])) if cand else V_EXIT
            return nodes, dom, loops, ipdom, V_EXIT

        def render_func(entry_b: int, indent: int = 1) -> str:
            nodes, dom, loops, ipdom, V_EXIT = analyze_cfg(entry_b)
            # Liveness
            use_b, def_b = {}, {}
            for b in nodes:
                raw = clean_block_stmts(b)
                u, d = set(), set()
                for sk, data in raw:
                    if sk == 'RAW':
                        u |= get_vars(data) - d
                    else:
                        for lv, rv in data:
                            u |= get_vars(rv) - d
                        for lv, rv in data:
                            if '[' not in lv: d.add(lv)
                            else: u |= get_vars(lv) - d
                ed = edges[b]
                if len(ed) > 2 and ed[2]:
                    u |= get_vars(_format_toks(ed[2])) - d
                if (ed[0] == 'RET' or not ed[1]) and raw:
                    last_sk, last_data = raw[-1]
                    if last_sk == 'ASSIGN' and last_data:
                        u |= {lv for lv, _ in last_data if '[' not in lv} - d
                use_b[b], def_b[b] = u, d

            live_in = {b: set() for b in nodes}
            live_out = {b: set() for b in nodes}
            changed = True
            while changed:
                changed = False
                for b in nodes:
                    lo = set()
                    for s in edges[b][1]:
                        if s in live_in: lo |= live_in[s]
                    li = use_b[b] | (lo - def_b[b])
                    if lo != live_out[b] or li != live_in[b]:
                        live_out[b], live_in[b] = lo, li
                        changed = True

            out_lines = []
            visited = set()

            def fmt_expr(s: str) -> str:
                s = re.sub(r"(\b[A-Za-z_]\w*(?:\[[^\]]+\]|\.[A-Za-z_]\w*)*)\['([A-Za-z_]\w*)'\]", r"\1.\2", s)
                return s

            def simplify_blk(b: int):
                raw = clean_block_stmts(b)
                ed = edges[b]
                cond_var = _format_toks(ed[2]) if len(ed) > 2 and ed[2] else None
                lines = []
                for sk, data in raw:
                    if sk == 'RAW':
                        lines.append(fmt_expr(data))
                    else:
                        lhs_s = ', '.join(fmt_expr(l) for l, _ in data)
                        rhs_s = ', '.join(fmt_expr(r) for _, r in data)
                        lines.append(f"{lhs_s} = {rhs_s}")
                return lines, cond_var

            def struct_region(b, stop_at, ind, active_loops=frozenset()):
                pad = "    " * ind
                while b != V_EXIT and b not in stop_at:
                    if b in active_loops:
                        break
                    if b in visited:
                        out_lines.append(f"{pad}-- [goto block_{b}]")
                        break
                    if b in loops and b not in active_loops:
                        lset = loops[b]
                        visited.add(b)
                        lines, cond_expr = simplify_blk(b)
                        for ln in lines:
                            out_lines.append(f"{pad}{ln}")
                        ed = edges[b]
                        cond_str = cond_expr or "true"
                        if ed[0] == 'BR' and len(ed[1]) == 2:
                            t_blk, f_blk = ed[1][0], ed[1][1]
                            if t_blk in lset and f_blk not in lset:
                                out_lines.append(f"{pad}while {cond_str} do")
                                struct_region(t_blk, stop_at | {b}, ind + 1, active_loops | {b})
                                out_lines.append(f"{pad}end")
                                b = f_blk
                                continue
                            elif f_blk in lset and t_blk not in lset:
                                out_lines.append(f"{pad}while not ({cond_str}) do")
                                struct_region(f_blk, stop_at | {b}, ind + 1, active_loops | {b})
                                out_lines.append(f"{pad}end")
                                b = t_blk
                                continue
                        out_lines.append(f"{pad}while true do")
                        for nxt in ed[1]:
                            if nxt in lset:
                                struct_region(nxt, stop_at | {b}, ind + 1, active_loops | {b})
                        out_lines.append(f"{pad}end")
                        break

                    visited.add(b)
                    lines, cond_expr = simplify_blk(b)
                    ed = edges[b]
                    ret_stmt = None
                    if (ed[0] == 'RET' or not ed[1]) and lines:
                        m_ret = re.match(r'^[A-Za-z_]\w* = \{(.*)\}$', lines[-1])
                        if m_ret:
                            inner = m_ret.group(1).strip()
                            ret_stmt = f"return {inner}" if inner else "return"
                            lines.pop()
                    for ln in lines:
                        out_lines.append(f"{pad}{ln}")
                    if ed[0] == 'RET' or not ed[1]:
                        out_lines.append(f"{pad}{ret_stmt or 'return'}")
                        break
                    elif ed[0] == 'JMP':
                        nxt = ed[1][0]
                        if nxt in active_loops:
                            break
                        b = nxt
                    elif ed[0] == 'BR' and len(ed[1]) == 2:
                        t_blk, f_blk = ed[1][0], ed[1][1]
                        merge = ipdom[b]
                        new_stop = stop_at | ({merge} if merge != V_EXIT else set())
                        cond_str = cond_expr or "true"
                        if t_blk == merge:
                            out_lines.append(f"{pad}if not ({cond_str}) then")
                            struct_region(f_blk, new_stop, ind + 1, active_loops)
                            out_lines.append(f"{pad}end")
                        elif f_blk == merge:
                            out_lines.append(f"{pad}if {cond_str} then")
                            struct_region(t_blk, new_stop, ind + 1, active_loops)
                            out_lines.append(f"{pad}end")
                        else:
                            out_lines.append(f"{pad}if {cond_str} then")
                            struct_region(t_blk, new_stop, ind + 1, active_loops)
                            out_lines.append(f"{pad}else")
                            struct_region(f_blk, new_stop, ind + 1, active_loops)
                            out_lines.append(f"{pad}end")
                        b = merge
                    else:
                        break

            struct_region(entry_b, set(), indent)
            return "\n".join(out_lines)

        chunks = [
            "-- Deobfuscated by Sttar Deobfuscator",
            "-- Target: WeAreDevs Obfuscator v1.0.0 (Static Analysis)\n",
        ]
        func_count = 0
        for fn, st_str, upv in closures:
            if st_str in obf_internals:
                continue
            b0 = find_block(int(st_str))
            if st_str == main_entry_id:
                for li, (_, lt) in enumerate(leaves):
                    if '__metatable' in _format_toks(lt):
                        b0 = li
                        break
            func_count += 1
            chunks.append(f"-- Function {fn}({st_str}, upvalues={upv})")
            chunks.append(f"local function func_{st_str}(...)")
            chunks.append(render_func(b0, indent=1))
            chunks.append("end\n")

        if main_entry_id:
            chunks.append(f"-- Entry Point\nfunc_{main_entry_id}()")

        return {
            "success": True,
            "code": "\n".join(chunks),
            "stats": {
                "functions": func_count,
                "blocks": len(leaves),
                "strings_decrypted": strings_decrypted,
            },
        }
    except Exception as e:
        return {"success": False, "error": f"Deobfuscation failed: {str(e)}"}
