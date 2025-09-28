import perps
import spot
import order
import time
from hyperliquid.utils import constants
import logging
from order import logger
class Monitor():
  def __init__(self):
    self.hyper_perps = perps.HyperPerps(constants.TESTNET_API_URL)
    self.bian_spot = spot.BianSpot(spot.BIAN_TEST_API_URL)
  # 简化 离清仓价格15% 则减仓直到满足15%
  def check(self):
    while True:
      try:
        user_state = self.hyper_perps.get_user_state()
        self.check_position_num(user_state)
        self.check_position_liq()
        self.check_liq_price()
        time.sleep(5)
      except Exception as e:
        print(e)
        time.sleep(1)

  def check_position_num(self, user_state):
    # 检查sz 是否匹配
    # 要求bian现货除了资金费，不允许其他持仓
    asset_position = user_state["assetPositions"]
    for one in asset_position:
      position = one["position"]
      # sz = -xxxx -为方向
      sz = abs(float(position["szi"]))
      coin = position["coin"]
      #if coin == "kPEPE":
      #  coin = "PEPE"
      spot_sz = self.bian_spot.get_asset_free_balance(coin)
      if abs(spot_sz - sz) > sz * 0.05:
        # 告警 但是不操作
        logger.error(f"error coin {coin} spot sz {spot_sz} and perp sz {sz} diff over 5%")
      if position["leverage"]["value"] != 3:
        logger.error(f"error coin {coin} leverage over 3")

  # 由于是cross 实际保证金公共用 简化逻辑为整体不超过4倍杠杆 超过都没了
  # 这里要求整体杠杆为3.5倍以下  
  # 例如开仓保证金100 仓位300  涨到350之后 保证金只剩一半 此时有危险 找到保证金金额降低到3.5倍以下
  def check_position_liq(self):
    user_state = self.hyper_perps.get_user_state()
    (account_value, totalNtlPos) = self.hyper_perps.get_account_info()
    force = False
    if totalNtlPos <= 3.5 * account_value:
      pass
    else:
      if totalNtlPos > 3.7 * account_value:
        force = True
      logger.info(f"leverage is unsafe total {totalNtlPos} account {account_value}")
      # 直接降低到3以下
      diff = totalNtlPos - 3 * account_value
      # 获取all coins and positionValue
      # coin_with_position_value = {}
      asset_position = user_state["assetPositions"]
      for one in asset_position:
        position = one["position"]
        sz = abs(float(position["szi"])) # sz = -xxxx -为方向
        coin = position["coin"]
        position_value = float(position["positionValue"])
        tmp_order = order.Order(coin)
        # if over then only close max
	# 无论如何 每次只关闭500u
        #close_sz = diff * 1.0 / (position_value / sz)
        close_value = 500
        if force:
          close_value = diff
        close_sz =close_value * 1.0 / (position_value / sz)
        logger.info(f"{coin} try to close {close_sz}")
        tmp_order.close_order(close_sz, force)
        # coin_with_position_value[coin] = position_value
        # 一次只处理一个
        break
  def check_liq_price():
    pass

if __name__ == "__main__":
  monitor = Monitor()
  monitor.check() 