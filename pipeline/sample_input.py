"""只读访问私有样例包。文件路径用私有口径解析，交给计算层的行使用公开口径。"""
import csv
import json
import os
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path


def data_root():
    # 未配置时回归测试可判断为无本地包；生成入口会报告缺失的对照表。
    return Path(os.environ.get("DEBPG_DATA") or Path(__file__).parent / ".unconfigured").resolve()


def mapping_file(location):
    explicit = os.environ.get("DEBPG_MAP")
    if explicit:
        return Path(explicit)
    for parent in (location, *location.parents):
        path = parent / "脱敏对照.json"
        if path.is_file():
            return path
    # 标准包可与案例包分开存放。
    base = data_root() if os.environ.get("DEBPG_DATA") else location
    return base.parent / "脱敏对照.json"


@lru_cache(maxsize=4)
def load_mapping(path):
    if not path.is_file():
        raise FileNotFoundError("请用 --root、--data 或 DEBPG_DATA 指定原始包，并将脱敏对照.json 放在包的上级目录，或设置 DEBPG_MAP")
    return Mapping(json.loads(path.read_text("utf-8")))


class Mapping:
    def __init__(self, config):
        self.terms = config["terms"]
        self.packages = config["packages"]
        self.offset = timedelta(days=config["date_offset_days"])
        self.start, self.end = map(date.fromisoformat, config["date_range"])
        self.codes = {public: raw for raw, public in self.terms.items() if raw.isdecimal()}

    @lru_cache(maxsize=65536)
    def stamp(self, value, reverse=False):
        match = re.match(r"^(\d{4})(-?)(\d{2})\2(\d{2})(.*)$", value)
        if not match:
            return value
        year, sep, month, day, rest = match.groups()
        moment = date(int(year), int(month), int(day))
        source = moment - self.offset if reverse else moment
        if self.start <= source <= self.end:
            shifted = source if reverse else moment + self.offset
            return shifted.strftime("%Y"+sep+"%m"+sep+"%d") + rest
        return value

    def private_part(self, name):
        if name in self.packages:
            return self.packages[name]
        if name.isdigit():
            return self.stamp(name, reverse=True)
        return re.sub(r"(?<=_)[CS]\d+(?=\.)", lambda m: self.codes[m[0]], name)

    def row(self, row):
        # 日期和标识只按字段转换，避免把浓度、累积量或阈值误当成代码。
        province = row.get("city_code", "")[:2] + "0000"
        for field in ("monitordate", "datadate", "correct_date", "predictiontime",
                      "currenttime", "operation_time", "public_time", "response_time", "relieve_time"):
            if row.get(field):
                row[field] = self.stamp(row[field])
        for field in ("citycode", "stationcode", "code", "city_code", "ac_citycode", "con_citycode",
                      "city_name", "province_name", "area_name"):
            if field in row:
                row[field] = self.terms.get(row[field], row[field])
        if "city_code" in row:
            row["province_id"] = self.terms.get(province, province)
        return row


def mapping(path):
    return load_mapping(mapping_file(Path(path).resolve()))


def private_path(path):
    path = Path(path).resolve()
    rules = mapping(path)
    # 已存在的路径前缀是调用方传入的目录，只有其后的公开名称需要反向映射。
    missing = []
    while not path.exists():
        missing.append(rules.private_part(path.name))
        path = path.parent
    return path.joinpath(*reversed(missing))


def available(path):
    return mapping_file(Path(path).resolve()).is_file() and private_path(path).is_dir()


def read(path):
    rules = mapping(path)
    with private_path(path).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            yield rules.row(row)


def read_models(path):
    if __package__:
        from . import compute
    else:
        import compute
    rules = mapping(path)
    models = compute.read_models(private_path(path))
    return public_models(models, rules)


def public_models(models, rules):
    if __package__:
        from .compute import model_order
    else:
        from compute import model_order
    result = {}
    for name, model in models.items():
        station = model["station"]
        if station in rules.terms:
            model["station"] = rules.terms[station]
        elif station not in rules.codes:
            raise ValueError("站点缺少公开代号，请补全本地脱敏对照表")
        model["issue"] = rules.stamp(model["issue"])
        for hour in model["hours"]:
            hour["time"] = rules.stamp(hour["time"])
        result[rules.terms.get(name, name)] = model
    return dict(sorted(result.items(), key=lambda item: model_order(item[0])))
