"""样板城市技能题的逐字段评分。用法：python pipeline/skill_grade.py answer.json 作答.md

退出码 0 全部一致，1 字段不符，2 文件或作答格式无效。
"""
import argparse
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"JSON 字段重复：{key}")
        obj[key] = value
    return obj


def invalid(value):
    raise ValueError(f"无效 JSON 数字：{value}")


def parse(source):
    return json.loads(source, parse_float=Decimal, parse_constant=invalid, object_pairs_hook=unique)


def extract(markdown):
    lines = markdown.rstrip().splitlines()
    if not lines or lines[-1].strip() != "```":
        raise ValueError("作答末尾须为封闭的 JSON 代码块")
    for index in range(len(lines) - 2, -1, -1):
        if re.fullmatch(r"\s*```json\s*", lines[index], re.I):
            result = parse("\n".join(lines[index+1:-1]))
            if not isinstance(result, dict):
                raise ValueError("末尾 JSON 须为对象")
            return result
        if lines[index].strip().startswith("```"):
            break
    raise ValueError("未找到末尾 JSON 代码块")


MISSING = object()


def compare(expected, actual, path="$"):
    """按字段名或数组位置核对；缺失和多余的嵌套分支也逐叶列出。"""
    container = expected if expected is not MISSING else actual
    if isinstance(container, (dict, list)):
        kind = type(container)
        if all(isinstance(item, kind) or item is MISSING for item in (expected, actual)):
            left = kind() if expected is MISSING else expected
            right = kind() if actual is MISSING else actual
            if left or right:
                if kind is dict:
                    for k in sorted(left.keys() | right.keys()):
                        yield from compare(left.get(k, MISSING), right.get(k, MISSING),
                                           f'{path}[{json.dumps(k, ensure_ascii=False)}]')
                else:
                    for i in range(max(len(left), len(right))):
                        yield from compare(left[i] if i < len(left) else MISSING,
                                           right[i] if i < len(right) else MISSING, f"{path}[{i}]")
                return
    match = (expected is not MISSING and actual is not MISSING and expected == actual
             and isinstance(expected, bool) == isinstance(actual, bool))
    if not match and isinstance(actual, Decimal) and type(expected) in (int, Decimal):
        digits = decimal_places(path)
        if digits is not None and expected - 1 <= actual <= expected + 1:
            with localcontext() as ctx:
                ctx.prec = max(ctx.prec, len(str(expected)) + digits + 2)
                match = actual.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_EVEN) == expected
    yield path, expected, actual, match


def decimal_places(path):
    """仅对确需修约的量放宽表示精度，计数、AQI 和日期一直精确比较。"""
    if '["六小时汇总"]' in path and path.endswith(("[1]", "[2]", "[3]")):
        return 1
    if '["分时段"]' in path and path.endswith(('["min"]', '["median"]', '["max"]')):
        return 2
    if '["逐小时比值"]' in path or path.endswith(tuple(
            f'["{k}"]' for k in ("滑动峰值", "峰值中位数", "峰值上限", "rolling_max", "平均调整",
                                 "pct", "nmb", "rmse", "r", "hit"))):
        return 2
    return None


def display(value):
    if value is MISSING:
        return "〈缺项〉"
    if isinstance(value, Decimal):
        return str(value)
    return json.dumps(value, ensure_ascii=False, default=str).replace("|", "\\|")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer", type=Path)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    try:
        expected = parse(args.answer.read_text("utf-8-sig"))
        result = extract(args.response.read_text("utf-8-sig"))
        rows = list(compare(expected, result))
    except (ValueError, OSError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print("| 字段 | 标准 | 作答 | 结果 |\n|---|---|---|---|")
    for path, left, right, ok in rows:
        print(f"| {path} | {display(left)} | {display(right)} | {'对' if ok else '错'} |")
    passed = sum(row[-1] for row in rows)
    print(f"\n通过 {passed}/{len(rows)} 项")
    return int(passed != len(rows))


if __name__ == "__main__":
    sys.exit(main())
