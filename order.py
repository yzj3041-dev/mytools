import sys
import perps
import spot
from hyperliquid.utils import constants
import logging

logging.basicConfig(level=logging.INFO, filename='funding.log', format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 有一个问题，可能coin不是一一对应的，例如kPEPE

class Order():
  def __init__(self, coin):
    self.coin = coin
    self.hyper_perps = perps.HyperPerps(constants.TESTNET_API_URL)
    self.bian_spot = spot.BianSpot(spot.BIAN_TEST_API_URL)
  
  # 这里假设按照hyper空单比例 3倍杠杆情况下开的size
  def open_order(self, usdc_num):
    # 0. 注意多次开，例如每次500u 或者 100u 防止深度不够触发问题难以解决
    # 1. 查看是否funding为正
    # 2. 查看是否支持cross
    # 3. 检查和现货差价, 如果check 100次失败 则返回失败
    retry_times = 0
    while not self.check_price(0.005) and retry_times < 100:
      retry_times += 1
      pass
    if retry_times == 100:
      return False
    # 计算size
    sz = self.hyper_perps.compute_size(self.coin, usdc_num)
    u_num_own = self.bian_spot.get_asset_free_balance("USDT")
    # 这里可能恰好差一点买入失败, 给一个1.05系数
    min_u_num_for_spot = sz * self.bian_spot.get_curent_price(self.coin) * 1.05
    if u_num_own < min_u_num_for_spot:
      log_str = f"{coin} open order bian USDT not enough {u_num_own} need {min_u_num_for_spot}"
      print("error " + log_str)
      logger.error(log_str)
      return False
    # hyperliquid sell
    (ok, short_price, short_qty) = self.hyper_perps.market_open(self.coin, usdc_num)
    if not ok:
      log_str = f"{coin} hyper market open failed"
      print("error " + log_str)
      logger.error(log_str)
      return False
    # bian buy
    (ok, long_price, long_qty) = self.bian_spot.market_order(self.coin, short_qty, "BUY")
    if not ok:
      # 风险 短时间内价格剧烈变化
      total_close_qty = 0.0
      retry_times = 0
      while abs(total_close_qty - short_qty) > 0.01 * short_qty and retry_times < 10:
         (close_ok, close_price, close_qty) = self.hyper_perps.market_close(self.coin, short_qty)
         total_close_qty += close_qty
         retry_times += 1
      if abs(total_close_qty - short_qty) > 0.01 * short_qty:
        log_str = f"{coin} need check manual total_cost_qty {total_close_qty} short_qty {short_qty}"
        print("fatal " + log_str)
        logger.error(log_str)
      return False
    log_str = f"{coin} success open order short_size:{short_qty} short_price:{short_price} long_size:{long_qty} long price:{long_price}"
    print(log_str)
    logger.info(log_str)
  # 这个接口很容易失败 调用时候加try expect
  def check_price(self, diff=0.005):
    try:
      # 这里用了midPrice
      hyper_perps_price = self.hyper_perps.get_current_price(self.coin)
      bian_spot_price = self.bian_spot.get_curent_price(self.coin)
      price_diff = (bian_spot_price - hyper_perps_price) * 1.0 / bian_spot_price
      # 一般合约价格大一些
      if hyper_perps_price <=  bian_spot_price * (1 + diff):
        # 为正最好
        log_str = f"{coin} spot price {bian_spot_price} perps price {hyper_perps_price} ok diff {price_diff}"
        print(log_str)
        logger.info(log_str)
        return True
      log_str = f"{coin} spot price {bian_spot_price} perps price {hyper_perps_price} diff too much {price_diff}"
      print(log_str)
      logger.info(log_str)
    except Exception as e:
      print(e)
      return False
    return False

  def close_order(self, sz, force=False):
    if not force:
      retry_times = 0
      while not self.check_price(0.005) and retry_times < 100:
        retry_times += 1
        pass
      if retry_times == 100:
        return False
    # 逐步降低 例如500U 500U 降低 防止深度不够
    (close_ok, close_price, close_sz) = self.hyper_perps.market_close(self.coin, sz)
    if close_ok:
      log_str = f"{coin} success close order close_size:{close_sz} close_price:{close_price}"
      print(log_str)
      logger.info(log_str)
      # 这里不一定成功
      (sell_ok, sell_price, sell_sz) = self.bian_spot.market_order(self.coin, close_sz, "SELL")
      if sell_ok and abs(sell_sz - close_sz) <= close_sz * 0.05:
        log_str = f"{coin} success close order close_size:{close_sz} close_price:{close_price} sell_size:{sell_sz} sell price:{sell_price}"
        print(log_str)
        logger.info(log_str)
        return True
      else:
        log_str = f"{self.coin} bian sell failed"
        print(log_str)
        logger.error(log_str)
    log_str = f"{self.coin} close order error"
    print(log_str)
    logger.error(log_str)
    return False


if __name__ == "__main__":
  coin = sys.argv[1]
  order = Order(coin)
  ## 开价值100u的单子
  #order.open_order(100)
  order.close_order(100)