"""
数据驱动 — 测试数据加载器
统一返回 list[dict] 格式，直接用于 pytest.mark.parametrize。
"""

import csv
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional
from common.logger import log


# 项目根目录
_PROJECT_ROOT = Path(__file__).parent.parent
_TESTDATA_DIR = _PROJECT_ROOT / "testdata"


class DataProvider:
    """统一数据加载器，根据文件扩展名自动选择解析方式。"""

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or _TESTDATA_DIR

    def load(self, filename: str) -> List[dict]:
        """加载测试数据文件，返回 list[dict]。

        Args:
            filename: 文件名（相对 testdata 目录）或绝对路径

        Returns:
            测试数据列表，每条数据为一个字典
        """
        file_path = Path(filename)
        if not file_path.is_absolute():
            file_path = self.data_dir / filename

        if not file_path.exists():
            raise FileNotFoundError(f"测试数据文件不存在: {file_path}")

        ext = file_path.suffix.lower()

        if ext in (".yml", ".yaml"):
            data = self._load_yaml(file_path)

        log.info(f"加载数据文件 [{file_path.name}]: {len(data)} 条用例")
        return data

    def load_cases(self, filename: str, filter_module: Optional[str] = None) -> List[dict]:
        """加载并过滤测试用例。

        Args:
            filename: 数据文件名
            filter_module: 模块过滤（可选）

        Returns:
            过滤后的测试数据列表
        """
        cases = self.load(filename)
        if filter_module:
            cases = [c for c in cases if c.get("module", "").lower() == filter_module.lower()]
        return cases

    # ------------------------------------------------------------------
    # 各格式解析器
    # ------------------------------------------------------------------

    def _load_yaml(self, file_path: Path) -> List[dict]:
        """解析 YAML 文件。

        支持两种结构:
            1. 顶层列表 — 每个元素是一条用例
            2. 顶层字典 — 按 module 分组，每个 module 下是用例列表
        """
        with open(file_path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)

        if raw is None:
            return []

        if isinstance(raw, list):
            return raw

        if isinstance(raw, dict):
            # 按 module 分组的结构: {module_name: [case1, case2, ...]}
            result = []
            for module_name, cases in raw.items():
                if isinstance(cases, list):
                    for case in cases:
                        if isinstance(case, dict) and "module" not in case:
                            case["module"] = module_name
                        result.append(case)
                elif isinstance(cases, dict):
                    cases.setdefault("module", module_name)
                    result.append(cases)
            return result

        return [raw]




# 全局单例
data_provider = DataProvider()


def load_test_data(filename: str) -> List[dict]:
    """快捷函数：加载测试数据。"""
    return data_provider.load(filename)
