"""断言工具：统一封装接口响应的校验方法
封装断言
本模块是测试用例的"验收标准库"，按校验层级从上到下组织：
  第一层 HTTP 状态码 → 第二层业务 code → 第三层字段级校验
  → 第四层列表/集合 → 第五层 JSON Schema → 第六层数据库一致性。

设计要点：
- 全部是静态方法，调用方以 `A.status_code(resp, 200)` 的函数式风格使用，无需实例化；
- 每个断言失败时拼装包含"期望/实际/上下文"的结构化消息，
  让 Allure/pytest 报告里的失败原因一眼可读，而不是一行裸比较结果；
- 断言通过时打 ✅ DEBUG 日志，形成"校验轨迹"便于回溯执行过程。

依赖关系：
- 依赖 common/logger.py 的 log 记录断言轨迹；
- json_schema 方法运行时延迟导入 utils/file_utils（避免顶层循环依赖）；
- db_consistency 的输入通常来自 common/db_utils.py 的查询结果；
- 被 http_client.py 之外的几乎所有测试用例使用。
"""

from typing import Any, Optional, Union
import json
from pathlib import Path

from common.logger import log


class Assertion:
    """
    企业级断言引擎（全部静态方法，无需实例化）

    Usage:
        from common.assertion import Assertion as A

        resp = client.get("/api/product/list")
        biz = BizResponse(resp)

        A.status_code(resp, 200)
        A.biz_success(biz)
        A.list_not_empty(biz.data)
        A.field_equal(biz.data[0], "status", "active")
    """

    # ================================================================
    # 第一层：HTTP 状态码断言
    # ================================================================

    @staticmethod
    def status_code(response, expected: int = 200) -> None:
        """
        断言 HTTP 状态码

        Args:
            response: requests.Response 对象
            expected:  期望的状态码（默认 200）

        Raises:
            AssertionError: 状态码不匹配
        """
        actual = response.status_code  # 如 200 / 404 / 500
        # assert 的消息刻意拼进请求方法和 URL、响应体前 500 字符，
        # 失败时不需重跑请求就能定位是哪个接口返回了什么错误页
        assert actual == expected, (
            f"HTTP 状态码不匹配\n"
            f"  期望: {expected}\n"
            f"  实际: {actual}\n"
            # f"  URL:  {response.request.method} {response.request.url}\n"
            # f"  响应体: {response.text[:500]}"
        )
        log.debug("✅ HTTP 状态码断言通过 | {}", actual)

    # ================================================================
    # 第二层：业务响应断言
    # ================================================================

    @staticmethod
    def biz_success(biz_response) -> None:
        """
        断言业务成功（code == 0）

        Args:
            biz_response: BizResponse 对象

        Raises:
            AssertionError: 业务 code != 0

        与 biz_code(0) 等价，但语义更直白：用于"只关心成功与否"的常用场景。
        """
        assert biz_response.success, (
            f"业务响应失败\n"
            f"  期望 code: 0\n"
            f"  实际 code: {biz_response.code}\n"
            f"  消息: {biz_response.message}"
        )
        log.debug("✅ 业务成功断言通过")

    @staticmethod
    def biz_code(biz_response, expected_code: int = 0) -> None:
        """
        断言业务 code

        Args:
            biz_response:  BizResponse 对象
            expected_code: 期望的业务 code

        Raises:
            AssertionError: code 不匹配

        适用场景：异常流测试（如断言 code == 1001 "参数错误"），
        成功流用 biz_success 即可。
        """
        actual = biz_response.code
        assert actual == expected_code, (
            f"业务 code 不匹配\n"
            f"  期望: {expected_code}\n"
            f"  实际: {actual}\n"
            f"  消息: {biz_response.message}"
        )
        log.debug("✅ 业务 code 断言通过 | {}", actual)

    # ================================================================
    # 第三层：数据结构断言
    # ================================================================

    @staticmethod
    def not_none(value: Any, name: str = "值") -> None:
        """断言不为 None"""
        # name 参数让失败消息指明是"哪个值"为 None（如 name="订单ID"）
        assert value is not None, f"{name} 为 None，期望为非 None 值"
        log.debug("✅ not_none 断言通过 | {}", name)
#—————————————————————————————##############—————————————————————————————————————
    @staticmethod
    def detail_equal(detail: Any, expected_detail: Any) -> None:
        """
        断言业务

        Args:
            detail:  str or list
            expected_detail: 期望的业务

        Raises:
            AssertionError: code 不匹配

        """
        actual = detail
        if isinstance(actual, str):
            assert actual == expected_detail, (
                f"业务 detail 不匹配\n"
                f"  期望: {expected_detail}\n"
                f"  实际: {actual}\n"
            )
            log.debug("✅ 业务 detail 断言通过 | {}", actual)
        else:
            actual = detail[0]
            s=[]
            for k, v in expected_detail.items():
                if k not in actual or v != actual[k]:
                    s.append(1)
            assert not s, (
                f"业务 detail 不包含期望子串\n"
                f"  期望: {expected_detail}\n"
                f"  实际: {actual}\n"
            )
            log.debug("✅ 业务 detail 断言通过 | {}", actual)

    @staticmethod
    def message_equal(message,expected_message):
        assert message == expected_message, (
                f"业务 message 不匹配\n"
                f"  期望: {expected_message}\n"
                f"  实际: {message}\n")

#———————————————————————————————################—————————————————————————————————————————-

    @staticmethod
    def field_exists(data: dict, field: str) -> None:
        """
        断言字典中存在指定字段

        Args:
            data:  字典
            field: 字段名（支持点号嵌套，如 "user.name"）

        本方法是第三层其余字段断言的"探路者"：field_equal/field_contains 等
        都先调用它确认路径可达，再做取值比较，层层拆分失败原因
        （"字段不存在"和"值不匹配"是两种不同的缺陷）。
        """
        keys = field.split(".")  # "user.name" → ["user", "name"]
        node = data              # node 是当前所在的字典层级
        path = []                # 记录已走过的键，用于失败时精确报出"断点在哪"

        for key in keys:
            path.append(key)
            # 沿途节点不是字典（如 data["user"] 是字符串）→ 后续键必达不了
            if not isinstance(node, dict):
                raise AssertionError(
                    f"字段路径不可达\n"
                    f"  路径: {' → '.join(field.split('.'))}\n"
                    f"  断点: {' → '.join(path)} (当前值不是字典，而是 {type(node).__name__})"
                )
            # 当前层字典里没有这个键 → 字段缺失
            if key not in node:
                raise AssertionError(
                    f"字段不存在\n"
                    f"  期望字段: {field}\n"
                    f"  实际字段: {list(node.keys())}\n"   # 列出实际有哪些键，辅助排查拼写错误
                    f"  断点: {' → '.join(path)}"
                )
            node = node[key]  # 下钻一层
        log.debug("✅ 字段存在断言通过 | {}", field)

    @staticmethod
    def field_equal(data: dict, field: str, expected: Any) -> None:
        """
        断言字段值等于期望值

        Args:
            data:     字典
            field:    字段名（支持点号嵌套）
            expected: 期望值
        """
        Assertion.field_exists(data, field)  # 先确认路径存在，把"缺字段"和"值不对"分开报

        # 与 field_exists 相同的下钻逻辑，取到目标值
        keys = field.split(".")
        node = data
        for key in keys:
            node = node[key]

        # 消息里附上两侧的类型名：接口测试最常见的坑是 "1"(str) vs 1(int)，
        # 类型信息能让这种隐式类型不匹配直接现形
        assert node == expected, (
            f"字段值不匹配\n"
            f"  字段: {field}\n"
            f"  期望: {expected!r} (类型: {type(expected).__name__})\n"
            f"  实际: {node!r} (类型: {type(node).__name__})"
        )
        log.debug("✅ 字段相等断言通过 | {} = {!r}", field, expected)

    @staticmethod
    def field_contains(data: dict, field: str, substring: str) -> None:
        """
        断言字段值包含指定子串

        Args:
            data:      字典
            field:     字段名
            substring: 期望包含的子串

        典型用途：断言提示文案（如 message 包含 "库存不足"）。
        """
        Assertion.field_exists(data, field)

        keys = field.split(".")
        node = data
        for key in keys:
            node = node[key]

        # 先 str(node) 再比较：让数值/列表类型的字段值也能做"包含"判断
        actual_str = str(node)
        assert substring in actual_str, (
            f"字段值不包含期望子串\n"
            f"  字段: {field}\n"
            f"  期望包含: {substring!r}\n"
            f"  实际值:   {actual_str[:200]}"   # 截断到 200 字符，防止超长值刷屏
        )
        log.debug("✅ 字段包含断言通过 | {} contains {!r}", field, substring)

    @staticmethod
    def field_not_empty(data: dict, field: str) -> None:
        """
        断言字段值非空（None/""/[]/{} 均视为空）
        """
        Assertion.field_exists(data, field)

        keys = field.split(".")
        node = data
        for key in keys:
            node = node[key]

        # 元组成员判断：一行覆盖四种"空"——None、空串、空列表、空字典
        # 注意 0 和 False 不算空（不在元组里），语义上"有值但为零"与"没值"不同
        assert node not in (None, "", [], {}), (
            f"字段值为空\n"
            f"  字段: {field}\n"
            f"  实际: {node!r}"
        )
        log.debug("✅ 字段非空断言通过 | {}", field)

    @staticmethod
    def field_in(data: dict, field: str, valid_values: list) -> None:
        """
        断言字段值在合法值列表中

        典型用途：枚举字段校验，如 status 只能是 ["active", "disabled"] 之一；
        失败消息把合法值列表原样给出，方便核对是数据问题还是期望值写错了。
        """
        Assertion.field_exists(data, field)

        keys = field.split(".")
        node = data
        for key in keys:
            node = node[key]

        assert node in valid_values, (
            f"字段值不在合法范围内\n"
            f"  字段: {field}\n"
            f"  实际: {node!r}\n"
            f"  合法值: {valid_values}"
        )
        log.debug("✅ 字段范围断言通过 | {} in {}", field, valid_values)

    @staticmethod
    def field_type(data: dict, field: str, expected_type: type) -> None:
        """
        断言字段值类型

        expected_type 可以是单个类型，也可以是类型元组（isinstance 语义），
        如 field_type(data, "price", (int, float)) 校验"数值类型"。
        """
        Assertion.field_exists(data, field)

        keys = field.split(".")
        node = data
        for key in keys:
            node = node[key]

        assert isinstance(node, expected_type), (
            f"字段类型不匹配\n"
            f"  字段: {field}\n"
            f"  期望类型: {expected_type.__name__}\n"
            f"  实际类型: {type(node).__name__}\n"
            f"  实际值: {node!r}"
        )
        log.debug("✅ 字段类型断言通过 | {} is {}", field, expected_type.__name__)

    @staticmethod
    def token_valida(data:dict):
        """判断token存在在，且是标准 JWT 三段式"""
        Assertion.field_exists(data, 'token')
        token = data['token']
        segments = token.split(".")
        assert len(segments) == 3, f"accessToken 不是标准 JWT 三段式: {token[:50]}..."

    #综合断言----------------根据yaml 用例excepted内容断言

    @staticmethod
    def assert_excepted(response,expected:dict):
        """ expected:用例中的expected内容"""
        Assertion.status_code(response,expected["http_status"])
        # 用 is not None 判断，而不是 expected.get("code")：
        # 0 是成功码（假值），异常用例又常写成 code: null，必须显式排除 None
        if expected.get("code") is not None:
            Assertion.biz_code(response, expected["code"])
        if expected.get("message"):
            Assertion.message_equal(response.message,expected["message"])
        if expected.get("detail"):
            Assertion.detail_equal(response.detail,expected["detail"])

    # ================================================================
    # 第四层：列表/集合断言
    # ================================================================

    @staticmethod
    def list_not_empty(data: Any) -> None:
        """
        断言列表非空

        两段式断言：先验类型（传错对象时报"类型错"而非"长度 0"），
        再验长度——失败原因更精确，不会把类型错误误报成空列表。
        """
        assert isinstance(data, list), (
            f"期望 list 类型，实际: {type(data).__name__}\n  值: {data!r}"
        )
        assert len(data) > 0, "列表为空，期望至少包含 1 个元素"
        log.debug("✅ 列表非空断言通过 | length={}", len(data))

    @staticmethod
    def list_length(data: list, expected: int) -> None:
        """断言列表长度"""
        actual = len(data)
        assert actual == expected, (
            f"列表长度不匹配\n  期望: {expected}\n  实际: {actual}"
        )
        log.debug("✅ 列表长度断言通过 | {}", actual)

    @staticmethod
    def list_length_gte(data: list, min_len: int) -> None:
        """断言列表长度 >= min_len"""
        actual = len(data)
        assert actual >= min_len, (
            f"列表长度不足\n  期望 >= {min_len}\n  实际: {actual}"
        )
        log.debug("✅ 列表长度>=断言通过 | {} >= {}", actual, min_len)

    # ================================================================
    # 第五层：JSON Schema 校验
    # ================================================================

    @staticmethod
    def json_schema(data: dict, schema_file: str) -> None:
        """
        使用 JSON Schema 校验数据结构

        Args:
            data:        待校验的字典
            schema_file: JSON Schema 文件路径

        Example:
            A.json_schema(user_data, "data/schemas/user_schema.json")

        说明：这是简化版 Schema 校验——只支持 required + properties 的
        存在性/类型检查，不引入 jsonschema 第三方库。对接口测试而言
        这两项已覆盖绝大多数结构校验需求，同时省去一个重依赖。
        """
        # 延迟导入：utils.file_utils 可能依赖本项目其他模块，
        # 顶层导入有循环依赖风险，放到调用点更安全
        from utils.file_utils import read_json

        schema = read_json(schema_file)  # 读入 Schema 定义文件，如 {"required": [...], "properties": {...}}

        # 校验每个字段的存在性和类型
        if "required" in schema:
            for field in schema["required"]:
                # 直接复用第三层的 field_exists，复用其精确的失败信息
                Assertion.field_exists(data, field)
                log.debug("  ✅ Schema 必填字段: {}", field)

        if "properties" in schema:
            for field, prop in schema["properties"].items():
                if field in data:  # 可选字段（不在 data 中）跳过类型检查
                    expected_type = prop.get("type")  # JSON Schema 类型名，如 "string"/"integer"
                    # JSON Schema 类型名 → Python 类型的映射；
                    # "number" 对应 (int, float)（JSON 里 1 和 1.0 都算 number）
                    if expected_type == "string":
                        Assertion.field_type(data, field, str)
                    elif expected_type == "number":
                        Assertion.field_type(data, field, (int, float))
                    elif expected_type == "integer":
                        Assertion.field_type(data, field, int)
                    elif expected_type == "boolean":
                        Assertion.field_type(data, field, bool)
                    elif expected_type == "array":
                        Assertion.field_type(data, field, list)
                    # 其他类型名（如 "object"/"null"）暂不支持，静默跳过

        log.info("✅ JSON Schema 校验通过 | {}", schema_file)

    # ================================================================
    # 第六层：数据库一致性断言
    # ================================================================

    @staticmethod
    def db_consistency(
        api_data: dict,
        db_record: Optional[dict],
        field_mapping: Optional[dict] = None,
    ) -> None:
        """
        断言接口返回数据与数据库记录一致

        Args:
            api_data:      接口返回的 data 字段
            db_record:     数据库查询的单行记录 (dict)
            field_mapping: 字段映射 {"api_field": "db_column", ...}，api-key与数据库中列名不同时
                          不传则直接按相同字段名对比

        Raises:
            AssertionError: 数据库记录不存在或字段不一致

        Example:
            # 接口返回: {"id": 1, "username": "test", "email": "a@b.com"}
            # DB 记录:   {"id": 1, "username": "test", "email": "a@b.com", "phone": "138"}
            A.db_consistency(biz.data, db_record)
            → 只对比 api_data 中存在的字段

        对比方向是"以接口为准"：只遍历 api_data 的字段，数据库里多出的列
        （如 phone）不参与对比——接口契约才是用例关心的核心。
        所有差异先收集再一次性抛出，避免"改一处漏一处"的反复跑用例。
        """
        # DB 查不到记录（execute_query_one 返回 None）是最常见的失败形态，单独给出明确报错
        assert db_record is not None, (
            "数据库一致性断言失败：数据库记录为 None\n"
            f"  接口数据: {api_data}"
        )

        mapping = field_mapping or {}   # 未传映射 → 空字典，get 走默认值即同名字段
        mismatches = []                 # 收集所有差异，最后合并成一条完整失败信息

        for api_field, api_value in api_data.items():
            # 字段名映射：接口叫 "userName"、数据库叫 "username" 之类的差异在这消解；
            # mapping 里没有该字段时退回同名对比
            db_field = mapping.get(api_field, api_field)

            if db_field not in db_record:
                mismatches.append(
                    f"  数据库缺少字段: {db_field} (接口字段: {api_field})"
                )
                continue  # 记下差异后继续比后面的字段，不中断循环

            db_value = db_record[db_field]

            # 类型归一化后对比（处理 int/str 混用）
            # 直接 == 比较会被 1 vs 1.0、"1"(str) vs 1 这类类型差异误判失败
            if _normalize(api_value) != _normalize(db_value):
                mismatches.append(
                    f"  {api_field}: API={api_value!r} vs DB={db_value!r}"
                )

        if mismatches:
            # 一次性抛出全部差异，报告里能看到完整对比结果，不必逐轮修
            raise AssertionError(
                f"数据库一致性断言失败\n" + "\n".join(mismatches)
            )

        log.info("✅ 数据库一致性断言通过 | 对比 {} 个字段", len(api_data))


# ================================================================
# 辅助函数  处理数据库中数据类型不同问题（便于对比）
# ================================================================

def _normalize(value: Any) -> Any:
    """类型归一化：将 Decimal/float/int/str 统一为可比较类型

    模块级私有函数（下划线前缀），专供 db_consistency 使用。
    背景：API JSON 里数值统一是 int/float，而数据库（尤其 MySQL）
    的 DECIMAL 列经驱动返回的是 Decimal 对象，直接比较会误报不一致。
    """
    if value is None:
        return None
    # Decimal → float
    # 用 to_eng_string 判定而非 isinstance(value, Decimal)：
    # 可以顺便覆盖其他"有该方法的数值类对象"，且避免显式 import decimal
    #to_eng_string 是 Decimal 对象的方法
    if hasattr(value, "to_eng_string"):
        return float(value)
    # bool 必须在 int 之前判断（bool 是 int 的子类）
    # ↑ 若先判 isinstance(value, (int, float))，True 会被转成 1.0，
    #   和 1 误判相等——布尔语义必须先拦截
    if isinstance(value, bool):
        return value
    # int/float 都转为 float 对比（容忍 1 vs 1.0）
    if isinstance(value, (int, float)):
        return float(value)
    # bytes → str
    # MySQL 的 BLOB/VARBINARY 列驱动返回 bytes，与 API 的字符串对比前需解码
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value  # 其余类型（str/list/dict 等）原样返回，按 == 直接比较
