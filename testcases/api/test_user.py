"""
用户模块测试用例

覆盖场景：
1. 获取用户列表（需登录）
2. 更新用户信息
3. 更新不存在的用户
4. 删除用户

与 fixtures 的配合：logged_in（conftest.py）负责注册+登录并注入 Token，
user_api 提供用户接口封装；二者以参数形式注入测试方法。
biz 对象约定：biz.success = HTTP 200 且 code == 0，biz.data 为响应 data。
"""
import allure
import pytest
from common.assertion import Assertion as A
from utils.data_generator import random_username, random_password,random_mobile,random_email
from common.db_utils import db
from config.settings import admin_user


@pytest.mark.p2
@allure.epic("API自动化测试")
@allure.feature("用户信息查询更新删除模块")
class TestUserCRUD:
    """用户 CRUD 操作

    优先级说明：p2 = 一般优先级，功能验证类用例，
    在完整回归中执行，不属于冒烟集。
    """

    @allure.story("管理员获取用户列表")
    @allure.title("管理员正常获取用户列表")
    def test_expired_get_user_list(self, admin_user_api):
        """获取用户列表：应该包含当前登录用户"""
        # admin_user_api 依赖已就绪：Token 已注入 client，admin_user_api.get_list() 可直接调用
        biz = admin_user_api.get_list()
        A.biz_success(biz)            # code == 0
        A.list_not_empty(biz.data)    # 列表不能为空（至少有当前用户自己）

        # 验证列表中包含当前用户
        # 把每条记录的 username 抽出来组成新列表，再判断当前用户是否在其中
        usernames = [u["username"] for u in biz.data]
        assert admin_user in usernames, (
            f"用户列表未包含当前用户 {admin_user}"
        )


    @allure.story("更新用户信息")
    @allure.title("更新已存在用户邮箱和手机号")
    def test_update_user_info(self, logged_in, user_api):
        """更新用户邮箱和手机号"""
        new_email = random_email('update')
        new_phone = random_mobile()

        # 传入 logged_in["user_id"]：更新的是"当前登录用户自己"，
        # Token 由 fixture 注入，服务端据此鉴权
        biz = user_api.update(logged_in["user_id"], email=new_email, phone=new_phone)
        A.biz_success(biz)
        A.field_equal(biz.data, "email", new_email)   # 返回体应立即反映新邮箱
        A.field_equal(biz.data, "phone", new_phone)   # 返回体应立即反映新手机号

        # 验证更新后 get_me 也返回新数据
        # 这是"二次确认"：不仅 update 接口返回新值，
        # 受保护的 /me 接口读到的也必须是新值（验证数据真正持久化）
        from apis.login_api import AuthApi
        auth = AuthApi()                    # 本地新建，不影响 fixture 共享的实例
        biz_me = auth.get_me()
        A.field_equal(biz_me.data, "email", new_email)

    @allure.story("更新用户信息")
    @allure.title("更新不存在的用户")
    def test_update_nonexistent_user(self, user_api):
        """更新不存在的用户：应返回失败

        注意不依赖 logged_in：即使未登录也允许先测参数校验，
        ID=99999 从未注册，服务端应拒绝更新。
        """
        biz = user_api.update(99999, email="test@test.com")
        assert not biz.success, "更新不存在的用户应该失败"


@pytest.mark.p2
@allure.epic("API自动化测试")
@allure.feature("用户信息查询更新删除模块")
@allure.story("普通用户操作")
class TestUserDelete:
    """用户删除"""

    @allure.title("删除存在的用户/用户自己注销")
    def test_delete_user(self, auth_api, user_api,admin_user_api):
        """管理员删除一个用户后，列表中不再包含该用户

        身份说明：
        - 注册接口无需 Token，用 auth_api（全局 client）即可；
        - 查询列表、删除用户统一走 admin_user_api（绑定独立的 admin_client），
          不再用 login_and_set_token("Test", ...) 把管理员 Token 写进全局 client。
        """
        # 创建一个新用户（用户名随机，避免 --reruns 重跑时撞"用户名已存在"）
        username = random_username("delete")
        biz = auth_api.register(username, "Test1234")
        A.biz_success(biz)
        user_id = biz.data["user_id"]       # 注册返回体里带 user_id，直接取用

        # 先确认在列表中
        # 登录该新用户并注入 Token，使后续 get_list 以"新用户"身份执行
        auth_api.login_and_set_token(username, "Test1234")
        biz_list = user_api.get_list()
        # 集合推导式把所有用户 id 收集成 set，便于 O(1) 判断包含关系
        ids_before = {u["id"] for u in biz_list.data}
        assert user_id in ids_before        # 删除前必须存在，否则删除用例失去意义

        # 2) 注销
        biz = user_api.delete(user_id)
        A.biz_success(biz)                  # 删除自身应成功（code == 0）
        # user_api.clear_token()              #清token避免全局污染

        # 3) 管理员再查列表：删除后不应再出现
        biz_list = admin_user_api.get_list()
        A.biz_success(biz_list)
        ids_after = {u["id"] for u in biz_list.data}
        assert user_id not in ids_after, f"用户 {user_id} 删除后仍出现在列表中"

        # 数据库一致性校验：users 表中不应再有该记录
        user_row = db.execute_query(
            "SELECT id FROM users WHERE id = %s",
            (user_id,),
        )
        assert not user_row


