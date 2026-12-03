"""卡片计算手算与样板城市七模式回归。执行 python -m unittest discover -s tests -v。"""
from pipeline import sample_input
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from pipeline import compute as c


REAL = sample_input.data_root() / "2054-01橙色预警" / "forecast" / "2054012220"
ROOT = Path(__file__).resolve().parents[1]


def hours(n, start="2054010100", **kw):
    t = datetime.strptime(start, "%Y%m%d%H")
    return [dict(time=(t+timedelta(hours=i)).strftime("%Y%m%d%H"),
                 **{p: v[i] if isinstance(v,list) else v for p,v in kw.items()}) for i in range(n)]


def model(rows):
    return dict(station="C001", issue="2053123120", hours=rows)


class Validity(unittest.TestCase):
    def test_rounding_and_limits(self):
        # 60.5靠偶数60，61.5靠62；CO的1.25取1.2，1.35取1.4。
        self.assertEqual([c.rnd(60.5),c.rnd(61.5),c.rnd(1.25,1),c.rnd(1.35,1)], [60,62,1.2,1.4])
        # 75位于60和115之间，100+向上取整(15×50/55)=114。
        self.assertEqual([c.iaqi("PM25",v) for v in (60,75,115,150)], [100,114,150,200])

    def test_ozone_fallback_and_ties(self):
        # HJ 633—2026 表 3 注 c：800 恰在 300 档；高于 800 时 IAQI 按 300 计，不再改用 1 小时值。
        for v,expected in [(800,300),(801,300)]:
            d=c.daily(model(hours(24,O3_8h=v,O3_1h=1000)))[0]
            self.assertEqual((d["aqi"],d["prim"]), (expected,["O3_8h"]))
        # 两个分指数刚好50，无首污；两者都到100，并列。
        self.assertEqual(c.aqi(dict(PM25=35,PM10=50)),(50,[]))
        self.assertEqual(c.aqi(dict(PM25=60,PM10=120)),(100,["PM25","PM10"]))

    def test_daily_19_20_and_missing_position(self):
        # 首日19×60，5小时缺测；次日20×60，除以20仍为60。
        hs=hours(48,PM25=[60]*19+[-999,None,"",None,-999]+[60]*20+[None]*4)
        r=c.w4_daily(hs)
        self.assertEqual([d["aqi"] for d in r["days"]],[None,100])
        self.assertEqual(r["missing_hours"]["PM25"][0],"2054010119")
        self.assertIn("PM25",r["missing_days"]["20540101"])
        self.assertEqual(c.daily(model(hs))[0]["conc"]["PM25"],-999)
        self.assertEqual(c.hourly_pm25(model(hs))["max"],60)

    def test_rolling_hours_and_gap(self):
        # 跨午夜24小时取12×40+12×80，均值60；去掉4个40为64，去掉5个则19小时无效。
        hs=hours(24,"2054010112",PM25=[40]*12+[80]*12)
        self.assertEqual(c.rolling(hs)["values"][-1],60)
        for i in range(1,5):
            hs[i]["PM25"]=None
        self.assertEqual(c.rolling(hs)["values"][-1],64)
        del hs[5]
        r=c.rolling(hs)
        self.assertEqual(len(r["times"]),24)
        self.assertIn("2054010117",r["raw_missing"])
        self.assertIsNone(r["values"][-1])

    def test_single_invalid_rolling_endpoint_breaks_run(self):
        # 第23至47号时标里，在24..47的窗内有5个缺测(24,27,30,33,47)。
        # 前一窗只有4个，后一窗滑出24号；因此仅47号中断。
        hs=hours(72,PM25=170,PM10=170)
        for i in [24,27,30,33,47]:
            hs[i]["PM25"]=-999
        a=c.p2_hourly(hs)
        self.assertEqual([i for i in range(23,72) if a["values"][i] is None],[47])
        self.assertEqual(c.p2_city_counts(a["values"])["H200"],24)  # 23..46、48..71 各24小时

    def test_ozone_valid_hours(self):
        # 6小时×100/6=100；5个不足，已有8小时产品也不能覆盖这个缺口。
        for n,v in [(5,None),(6,100)]:
            hs=hours(24,O3_1h=[None]*16+[100]*n+[None]*(8-n),O3_8h=100)
            self.assertEqual(c.rolling(hs,"O3_1h",8)["values"][-1],v)
            self.assertIsNone(c.w4_daily(hs)["days"][0]["conc"]["O3_8h"])

    def test_empty_model_and_invalid_windows(self):
        # PM25全缺仍有24个PM10=250，日AQI=150；空模式不参与，短窗无法评估预警。
        m=model(hours(24,PM25=-999,PM10=250))
        s=c.split_models({"空":model([]),"粗颗粒物":m})
        self.assertEqual(s,{"included":["粗颗粒物"],"excluded":["空"]})
        self.assertEqual(c.daily(m)[0]["aqi"],150)
        self.assertIsNone(c.p2({"a":model(hours(1,PM25=10,PM10=10))})["level"])


class Warnings(unittest.TestCase):
    def test_duration_boundaries(self):
        # 对比标准要求的整小时时长；同一阈值恰等于时不计入更高档。
        for v,n,expected in [(201,23,"未达到"),(201,24,"黄色"),(201,35,"黄色"),(201,36,"橙色"),
                             (151,35,"未达到"),(151,36,"黄色"),(151,47,"黄色"),(151,48,"橙色"),
                             (301,47,"橙色"),(301,48,"红色"),(200,24,"未达到"),(150,48,"未达到")]:
            with self.subTest(aqi=v,hours=n):
                self.assertEqual(c.p2_city_counts([v]*n)["level"],expected)
        # H200=48，H300分别23与24；仅后者红色。上限提醒从72开始。
        self.assertEqual(c.p2_city_counts([301]*23+[201]*25)["level"],"橙色")
        self.assertEqual(c.p2_city_counts([301]*24+[201]*24)["level"],"红色")
        self.assertFalse(c.p2_city_counts([201]*71)["upper_limit"])
        self.assertTrue(c.p2_city_counts([201]*72)["upper_limit"])

    def test_coarse_pm_and_province(self):
        # PM10=420分指数300，61个小时有38个完整窗口，橙色；另一个清洁模式不应否决。
        dirty=model(hours(61,PM25=20,PM10=420))
        clean=model(hours(61,PM25=20,PM10=50))
        r=c.p2({"粗":dirty,"净":clean})
        self.assertEqual((r["reached"],r["models"]["粗"]["max"],r["level"]),(["粗"],300,"橙色"))
        # 省级95小时原始浓度251，72个严重窗口同时满足重度72、严重24。
        p=c.p2_prov_counts(hours(95,PM25=251))
        self.assertEqual([p[k] for k in ("H_mid","H_heavy","H_severe","N_short","level")],[72,72,72,95,"红色"])

    def test_p1_duration_and_interruption(self):
        # 两小时61后25小时60，回落点是第2号，持续2；最后一个未来小时缺失则不能确认。
        ts=[h["time"] for h in hours(27)]
        r=c.p1_process(ts,[61]*2+[60]*25)
        self.assertEqual((r["start"],r["end"],r["duration"]),(ts[0],ts[2],2))
        r=c.p1_process(ts,[61]*2+[60]*24+[None])
        self.assertIsNone(r["end"])
        self.assertEqual(r["status"],"缺测中断")
        # 23小时展开后6个小时滑动均值为70。两峰首次分别在0和23号时标。
        r=c.p1({"A":model(hours(29,PM25=70))})["models"]["A"]
        self.assertEqual((r["hourly_peak"]["index"],r["rolling_peak"]["index"]),(0,23))

    def test_p3_rebound_and_truncation(self):
        # T0 为第1个低值钟点，第36个钟点超线为反弹；再晚一小时则是下一次过程。
        ts=[h["time"] for h in hours(74)]
        r=c.p3_release(ts,[150]*35+[151]+[150]*38)
        self.assertEqual([r[k] for k in ("T0","rebound","next_fall","release")],[ts[0],ts[35],ts[36],ts[36]])
        # 只有35个低值或第36个钟点缺测都不能判解除。
        self.assertIsNone(c.p3_release(ts[:35],[150]*35)["release"])
        self.assertIsNone(c.p3_release(ts[:36],[150]*35+[None])["release"])

    def test_p3_observed_history(self):
        # 昨日与未来原值全低于阈值。2天实况给足滑窗，预报第1小时即有证据，后续36小时达标。
        obs=hours(48,PM25=55,PM10=100)
        fc=model(hours(72,"2054010300",PM25=55,PM10=100))
        for role in ("city","prov"):
            r=c.p3(obs,{"A":fc},"黄色",role)
            self.assertTrue(r["observed_below"])
            self.assertEqual(r["earliest"],"2054010300")
        self.assertFalse(c.p3(obs,{"A":fc},"黄色")["models"]["A"]["seven_days_verified"])

    @unittest.skipUnless(sample_input.available(REAL),"本机无样板城市七模式数据包")
    def test_sample_2054012220(self):
        # 样板城市2054-01-23至29日。逐小时取两项分指数的大值，再按>150/>200/>300数最长段。
        # MODELA的72/26/0、DNN的62/32/0均由H150>=48达到橙色；CMAQ的35/16/0差一小时才到黄色。
        expected={"MODELA":(72,26,0),"神经网络 DNN":(62,32,0),"CAMx":(21,0,0),"CMAQ":(35,16,0),
                  "NAQPMS":(13,0,0),"WRF-Chem":(22,0,0),"动态择优 OEF":(0,0,0)}
        r=c.p2(sample_input.read_models(REAL))
        self.assertEqual(set(r["models"]),set(expected))
        for n,row in r["models"].items():
            self.assertEqual(tuple(row[k] for k in ("H150","H200","H300")),expected[n])
            self.assertEqual(row["level"],"橙色" if n in ("MODELA","神经网络 DNN") else "未达到")
        self.assertFalse(r["upper_limit"])
        self.assertEqual(set(r["reached"]),{"MODELA","神经网络 DNN"})


class ForecastAndAssessment(unittest.TestCase):
    def test_d2_night_and_even_median(self):
        # 18..23时6个20与次日00..05时6个80，夜均50；另一个模式70，合并中位60。
        a=hours(78,PM25=[20]*24+[80]*6+[20]*48,PM10=20,O3_8h=0)
        b=hours(78,PM25=70,PM10=20,O3_8h=0)
        r=c.d2({"a":model(a),"b":model(b)},{"20540101":"优"})
        self.assertEqual(len(r["rows"]),9)
        night=r["rows"][2]
        self.assertEqual((night["median"],night["level"],night["models"]["a"]["PM25"]["n"]),(60,"良",12))
        self.assertIn("20540101",r["mismatches"])
        # 同一批小时PM10改为350，对应中度，两模式都选PM10。
        r=c.d2({"a":model([dict(h,PM10=350) for h in a])})
        self.assertEqual(r["rows"][2]["primary"],"PM10")

    def test_d3_changes(self):
        # 中值65→95，恰增30；末两次级别只变一次，130命中最新范围，误差从35降到0。
        rows=[dict(issue=str(i),target="t",fc_lo=a,fc_hi=b,level=l)
              for i,(a,b,l) in enumerate([(60,70,"良"),(90,100,"良"),(120,140,"轻")])]
        r=c.d3(rows[::-1],[dict(target="t",obs_aqi=130)])["targets"]["t"]
        self.assertTrue(r["changes"][0]["significant"])
        self.assertEqual((r["stability"],r["direction_correct"],r["hit"]),("基本稳定",True,True))

    def test_w1_and_m2_rates(self):
        # 正式浮动范围分别为 [52,78]、[85,127]、[28,48]，三天范围均未命中。
        rows=[dict(date="a",lead_h=24,fc_lo=50,fc_hi=80,fc_level="良",obs_aqi=101,obs_level="轻",
                   fc_primary="PM2.5",obs_primary="PM10",model_med=96),
              dict(date="b",lead_h=24,fc_lo=96,fc_hi=115,fc_level="良-轻",obs_aqi=130,obs_level="轻",
                   fc_primary="PM2.5/PM10",obs_primary="PM10"),
              dict(date="c",lead_h=24,fc_lo=25,fc_hi=50,fc_level="优",obs_aqi=50,obs_level="优",
                   fc_primary="—",obs_primary="—")]
        w=c.w1(rows,[dict(date="a",item="wind_ms",fc=3,obs=2)])
        self.assertEqual((w["worst"]["date"],w["worst"]["range_error"],w["worst"]["reasons"]),("a",21,["风速报大"]))
        m=c.m2(rows)["groups"]["24"]
        for k,pct in [("level",200/3),("aqi",0),("primary",50),("low",100/3),("cross",100/3)]:
            self.assertAlmostEqual(m["all"][k]["pct"],pct)
        self.assertEqual((m["polluted"]["N"],m["polluted"]["insufficient"]),(2,True))

    def test_w2_old_interval_and_counts(self):
        # PM2.5 AQI82反推(59.8,60.6]跨60，83反推(60.6,61.4]确定。
        # PM10 AQI86反推(120,122]，开区间必超；已知PM2.5恰60不超。
        rows=[dict(year="2053",date=str(i),aqi=a,primary=p,pm25=v,pm10=w)
              for i,(a,p,v,w) in enumerate([(82,"PM2.5",None,None),(83,"PM2.5",None,None),
                                             (86,"PM10",None,None),(82,"PM2.5",60,120),(301,"PM10",0,0)])]
        r=c.w2(rows)["years"]["2053"]
        self.assertEqual((r["additional"],r["counts"]["重及以上"]),([2,3],1))

    def test_w4_ensemble(self):
        # 100、101中位100.5修约100。100与151差51应报分歧；同票各半保留两项。
        ds=[dict(aqi=100,prim=["PM25"]),dict(aqi=101,prim=["PM10"])]
        self.assertEqual(c.w4_ensemble(ds)["median"],100)
        r=c.w4_ensemble([ds[0],dict(aqi=151,prim=["PM10"])])
        self.assertEqual((r["split"],set(r["prim"])),(True,{"PM25","PM10"}))
        # 连续两天AQI=100，范围均为90..110，合并为一个时段。
        w=c.w4({"A":model(hours(48,PM25=60))})
        self.assertEqual(len(w["segments"]),1)
        self.assertEqual(w["segments"][0]["end"],"20540102")

    def test_p5_evidence(self):
        # PM10从100到300，比值60/300=0.2；上游早1小时破250；风速增至4、湿度降至39，四条齐全。
        hs=hours(3,pm25=[50,60,50],pm10=[100,300,160],wind_ms=[2,4,2],rh_pct=[60,39,40])
        up=[dict(time=h["time"],city="上游",pm10=v) for h,v in zip(hs,[300,160,140])]
        r=c.p5(hs,up)
        self.assertEqual((r["count"],r["upstream"]["上游"]["lead_hours"],r["improvement"]),(4,1,hs[2]["time"]))
        self.assertEqual(r["rows"][1]["ratio"],0.2)
        self.assertIsNone(c.p5_ratios(hours(1,pm25=20,pm10=0))["rows"][0]["ratio"])

    def test_m1_target_and_episodes(self):
        # 目标60×4减去已过40×2，剩余上限80；中性(80+200)/4=70，同比(70-50)/50=40%。
        r=c.m1_target([40,40],[50]*4,[100,100],60)
        self.assertEqual((r["cap"],r["scenarios"]["中性"]["change_pct"],r["judgement"]),(80,40,"完成难度大"))
        # 61、60、62中间仅1清洁日，合并；两个60隔开后重新计数。缺测不充当可合并的清洁日。
        vals=[61,60,62,60,60,61,None,61,60,60,90]
        ds=[dict(date=f"205401{i:02}",pm25=v) for i,v in enumerate(vals,1)]
        r=c.m1_processes(ds)
        self.assertEqual((r["count"],r["near"][0]["end"],r["extended"]),(4,"20540103",{"205401中旬":1}))
        self.assertIsNone(c.m1([],[],ds,60)["scenarios"]["中性"]["mean"])

    def test_m3_metrics_and_minimum_samples(self):
        # 7天实况1..7，预报2..8，误差恒1；NMB=7/28×100=25%，RMSE=1，相关=1。
        rows=[dict(model="A",date=i,pollutant="PM25",fc=i+1,obs=i) for i in range(1,8)]
        rows+= [dict(r,model="B",fc=r["obs"]) for r in rows[:6]]
        result=c.m3(rows)
        r=result["metrics"]["PM25"]["A"]
        self.assertEqual((r["nmb"],r["rmse"],r["r"],r["bias"]),(25,1,1,"系统偏高"))
        self.assertEqual(result["reference"]["PM25"],["A"])
        # AQI实况恒0、预报0，无污染日，NMB及相关无分母，级别全中。
        r=c.m3([dict(model="A",date=i,pollutant="AQI",fc=0,obs=0) for i in range(7)])
        self.assertEqual(r["no_polluted"],["A"])
        self.assertEqual([r["metrics"]["AQI"]["A"][k] for k in ("nmb","r","hit")],[None,None,100])

    def test_distinguish_types_and_missing_keys(self):
        # 布尔True不能冒充1；缺的中位数字段、多的max均应报出，1和1.0数值相同。
        s=c.compare_answer({"a":True,"median":1,"b":[1]}, {"a":1,"max":1,"b":[1.]})
        self.assertFalse(s["match"])
        self.assertEqual(len(s["differences"]),3)

    def test_cli_generation_and_check(self):
        # 168小时均为空，无可评估的模式；标准答案与空模型表一致，伪造黄色则应退出1。
        with tempfile.TemporaryDirectory() as tmp:
            inp,ans=(Path(tmp)/n for n in ("input.json","answer.json"))
            inp.write_text('{"models": {}}',encoding="utf-8")
            cmd=[sys.executable,str(ROOT/"pipeline/compute.py"),"--card","P2","--input",str(inp),"--field","level"]
            env=dict(__import__("os").environ,PYTHONIOENCODING="utf-8")
            generated=subprocess.run(cmd,check=True,capture_output=True,encoding="utf-8",env=env)
            self.assertEqual(json.loads(generated.stdout),{"level":None})
            for value,code in [(None,0),("黄色",1)]:
                ans.write_text(json.dumps(dict(level=value)),encoding="utf-8")
                done=subprocess.run(cmd+["--answer",str(ans)],capture_output=True,encoding="utf-8",env=env)
                self.assertEqual(done.returncode,code)
                self.assertEqual(json.loads(done.stdout)["match"],code==0)


class AdditionalBoundaries(unittest.TestCase):
    def test_five_point_cutoff(self):
        # 实况20天均50。A预报0，20/20同级但RMSE=50；B预报19个50、一个51，命中19/20。
        # 相差恰5个百分点，选A；改为21天差100/21<5，改选RMSE小的B。
        for n,winner in [(20,"A"),(21,"B")]:
            rows=[]
            for i in range(n):
                for name,fc in [("A",0),("B",51 if i==0 else 50)]:
                    rows.append(dict(model=name,pollutant="AQI",date=i,fc=fc,obs=50))
            self.assertEqual(c.m3(rows)["reference"]["AQI"],[winner])

    def test_province_combination_and_short_hours(self):
        # 71个原值120有48个中度窗口，却无小时浓度>150；将第24小时改151，滑动均值最多121.3。
        hs=hours(71,PM25=120)
        self.assertEqual(c.p2_prov_counts(hs)["level"],"未达到")
        hs[23]["PM25"]=151
        self.assertEqual(c.p2_prov_counts(hs)["level"],"黄色")
        # 95个原值相同构造72个中度窗口，一个短时峰同理升到橙色。
        hs=hours(95,PM25=120)
        hs[23]["PM25"]=151
        self.assertEqual(c.p2_prov_counts(hs)["level"],"橙色")

    def test_rolling_observed_downgrade_and_gap(self):
        # 24小时AQI201即黄色。先累计24小时后开始的第25时标仅满足黄色；
        # 第36时标已橙色，黄色连续段只有12小时，不能认定36小时稳定降级。
        states=c.p3_city_levels([201]*60)["levels"]
        self.assertEqual(states.count("黄色"),12)
        # 实况225（重度），预报95。滚动均值逐小时跌落，首次低值之后，未来第36小时反弹应被发现。
        rows=hours(72,PM25=225,PM10=100)
        fc=model(hours(168,"2054010400",PM25=[95]*30+[225]*48+[95]*90,PM10=100))
        r=c.p3(rows,{"A":fc},"橙色")
        self.assertFalse(r["observed_below"])
        self.assertIsNotNone(r["models"]["A"]["rebound"])
        self.assertTrue(r["models"]["A"]["merge"])

    def test_p3_gap_counts_from_last_high_in_observations(self):
        # 盲测分歧后补的守卫：间隔从本次过程最后一个超线小时（在实况里）算起。
        # 实况前 48 小时重度、后 48 小时低值；预报 30 小时低值后反弹：间隔约 48+30 小时，不合并。
        obs=hours(96,PM25=[225]*48+[40]*48,PM10=60)
        fc=model(hours(168,"2054010500",PM25=[40]*30+[225]*48+[40]*90,PM10=60))
        self.assertFalse(c.p3(obs,{"A":fc},"橙色")["models"]["A"]["merge"])
        # 实况末尾仍是重度：预报低值 30 小时后反弹，滑动平均回落后的低值段不足 36 小时，合并。
        obs=hours(96,PM25=225,PM10=60)
        self.assertTrue(c.p3(obs,{"A":fc},"橙色")["models"]["A"]["merge"])
        # 实况最后 20 小时已低（滑动平均在实况里就回落），预报 2 小时后反弹：间隔 17 小时，仍要合并。
        # 旧算法只看预报前一小时，会漏掉这次合并。
        obs=hours(96,PM25=[225]*76+[40]*20,PM10=60)
        fc=model(hours(168,"2054010500",PM25=[40]*2+[225]*48+[40]*118,PM10=60))
        r=c.p3(obs,{"A":fc},"橙色")["models"]["A"]
        self.assertTrue(r["merge"])
        self.assertEqual(r["second_process"][0]["gap_hours"],17)
        # 第 2 轮盲测后补：实况全低，预报里两次未来过程之间间隔不足 36 小时，
        # 与本次过程无关，不触发“按一次过程处理”（只列出间隔）。
        obs=hours(96,PM25=40,PM10=60)
        fc=model(hours(168,"2054010500",PM25=[40]*30+[225]*30+[40]*20+[225]*30+[40]*58,PM10=60))
        r=c.p3(obs,{"A":fc},"橙色")["models"]["A"]
        self.assertFalse(r["merge"])
        self.assertTrue(r["second_process"])

    def test_tied_primaries_and_missing_median(self):
        # 三模式各投不同首污，一票不是半数，留待核实；全缺测的模型日没有中位数。
        ds=[dict(aqi=110,prim=[p]) for p in ("PM25","PM10","NO2")]
        self.assertTrue(c.w4_ensemble(ds)["review_tie"])
        self.assertEqual(c.w4_ensemble(ds)["prim"],[])
        self.assertIsNone(c.w4_ensemble([dict(aqi=-999,prim=[])])["median"])

    def test_d2_ozone_validity(self):
        # 一整天只有5个有效臭氧小时，虚假的8小时产品400一律无效；PM25=35仍是优。
        hs=hours(78,PM25=35,O3_1h=[100]*5+[None]*73,O3_8h=400)
        d=c.d2({"a":model(hs)})["rows"][0]
        self.assertEqual((d["primary"],d["level"]),("PM25","优"))

    def test_fully_missing_and_old_json(self):
        # 24个-999没有任一有效分指数，不会变成零或优，旧JSON保留三个日字段和各项浓度。
        d=c.daily(model(hours(24,**{p:-999 for p in c.BP})))[0]
        self.assertEqual(d,dict(d="20540101",aqi=-999,prim=[],conc={p:-999 for p in c.POLS}))

    def test_reader_blank_and_duplicate_hours(self):
        # 时间列之后是制表符空列，PM25为缺测，PM10保持120；同钟点重复不能贡献两份有效小时。
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"demo_2054010120_d03_C001.txt"
            p.write_text("time\tPM25\tPM10\n2054010200\t\t120\n",encoding="utf-8")
            rows=c.read_models(folder)["DEMO"]["hours"]
            self.assertEqual((rows[0]["PM25"],rows[0]["PM10"]),(None,120))
            with self.assertRaisesRegex(ValueError,"重复"):
                c.rolling(rows+rows)


if __name__ == "__main__":
    unittest.main()
