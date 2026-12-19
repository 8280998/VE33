#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Aero（新系统）sAERO 批量分配 / 领取 + 组 LP / LP 奖励 —— Qt 界面版 v12

界面（极简）：
- inputdata 粘贴框：粘贴一笔 allocate 交易的 inputdata 后自动解析，并立即替换
  分配目标池（无需再点按钮；日志显示解析结果。框为空时用默认 WETH/cbBTC 池，
  清空已粘贴内容也会恢复默认池；内容无效时不会启动分配）。
- 第一行按钮：分配・试运行 / 分配・执行 / 领取・试运行 / 领取・执行 / 停止，
  同行有地址间隔（随机秒数区间）与「随机打乱」「强投」勾选与 Gas（0=自动估算；实测一笔 allocate 约需 105 万 gas，RPC 估算报错时填 2000000 手动值）。
- 第二行按钮（v6 新增，与第一行共用间隔/打乱/Gas）：组LP・试运行 / 组LP・执行 /
  LP奖励・试运行 / LP奖励・执行，同行有「最小入池 $」与「滑点 bps」（组 LP 用）。
- 下方为日志框。私钥固定读脚本同目录（或当前目录）的 vote.txt，每次运行前重新读取；
  RPC 固定 mainnet.base.org，不在界面显示。

逻辑（与 aero_allocate_batch.py 一致，均已链上核实）：
- 分配：枚举每钱包全部 sAERO 仓位，全额投目标池，调 Allocator.allocate
  （编码已用两笔真实交易逐字节复刻验证）；跳过判断是「池感知」的（v9）：只有已全额
  且全部投在目标池才跳过；已全额但在别的池，不勾强投也会整体改投到目标池；
  「强投」只剩一个含义：已在目标池全额投好也要重投一遍（刷新冷却）。是否可投以 eth_call 模拟为准。
- 领取：调 Allocator.claimRewards 领手续费（earnedFees）+ 激励（earnedIncentives），
  池与奖励管理器全部按仓位链上分配自动识别，无需设置池/代币合约。
- 新系统没有 rebase，sAERO 面值固定，收益只走领取这条线。
- 组 LP（并入 aero_lp_qt_v6 的已验证逻辑）：AERO/USDC 全范围池 0xF634058d…，
  按低边组（不调平、不换币），经 MetaRouter 一笔原子完成组 LP + 100% 质押进
  gauge 0xd424BA8c…；编码与用户手动 tx 逐字节比对验证；授权按需 + 轮询确认、
  execute 模拟重试、质押复核轮询 60 秒，复核超时记「待复核」不算失败。
- v12 提速（2026-12-19，用户反馈 v11 全集扫描太慢）：v11 对候选管理器逐个 program
  串行查 earnedIncentives（单个 34-program 的管理器就要约 70 次串行 RPC，实测约
  50 秒/仓位）。v12 改为：earnedIncentives 全部 Multicall3 批量读（programId 由协议
  顺序分配 1..incentiveCount、源码核实无缺口，批量失败的个别项逐个补读）；管理器
  元信息（incentiveCount/token0/token1）按管理器整批缓存、只查一次；复核的手续费
  读取也改批量。扫描范围与拼参逻辑与 v11 完全一致，活链实测三仓位待领逐项金额与
  v11 相同，耗时降到 3–7 秒/仓位（首个仓位含一次性全集枚举）；分叉用 v12 本体执行
  7217：一笔领完 42 项、复核全归零、独立重扫无可领。
- v11 修复（2026-12-19，用户反馈「有多个奖励时只领取其中一个」）：根因是 v10 及以前的
  领取只扫仓位「当前」分配的池（LeafVoter.allocatedGauges 只返回现池）——仓位以前投过
  的池里累积的手续费/激励不会跟着分配走、也不会被扫到。实测 tokenId 6032/7305 现池
  只有尘埃，但旧池 0x77E3… 的管理器里还躺着约 812 / 761 AERO 待领（手续费 307/288 +
  激励 program 1 的 503/472 等），WETH/cbBTC 管理器里也各有零头。v11 改为全集扫描：
  经 FactoryRegistry 枚举全部 gauge→奖励管理器（当前 344 个，Multicall3 批量读、
  每批运行只枚举一次并缓存），逐个查 earnedFees + 检查点索引筛出有历史的，再逐个
  program 查 earnedIncentives，全部拼进同一笔 claimRewards 一次领完（已在 Base 分叉
  上用 6032 实测：一笔 3 个手续费 + 32 个激励 claim、gas 约 567 万、领后三处全归零；
  7158 的 22 个 program 也已在分叉复测全领）。领取后复核改为手续费+激励一起复查并
  报剩余。无当前分配的仓位不再跳过（历史池可能仍有待领）。
- v10 界面修正（2026-12-16，用户要求恢复原版操作）：移除「解析目标池」按钮，
  inputdata 一粘贴就自动解析并替换默认目标池；清空输入框恢复默认池。编辑中的
  半截/无效内容不刷失败日志、也不会误改目标池，但启动分配前会严格复核并拦截。
- v9 修正（2026-11-09，用户反馈「不勾强投就不执行投票」）：v8 及以前的跳过判断只看
  链级总额、不看投在哪个池——仓位已全额投在别的池时，换目标池跑分配会被全部跳过、
  什么都不发生；勾强投虽能改投（普通全额仓位实测模拟通过，不会报错，之前的崩溃只是
  超额仓位的负 delta，已在 v7 修掉），但不该靠强投。v9 改为池感知判断（见上）。
- v8 新增（2026-11-09，用户指定）：第一行加「最小分配」设定（默认 10 AERO）——分配时
  仓位可分配额小于该值的跳过（用户理由：这类小仓位多为没锁满 4 年、接近解锁期限的，
  不值得再投；经确认按金额而非剩余锁仓时间过滤），填 0 关闭；只作用于分配，领取/LP 不受影响。
- v7 修复（2026-11-09）：①超额分配仓位（链级已分配 > 当前余额，如部分 sAERO 被转出/
  存入 Autopilot 后）——v6 在强投时算出负 delta、构造交易抛异常且没人接住，PyQt 把逃出
  QThread.run() 的异常当致命错误 abort 了整个进程（整批中断）。合约本身也不允许调减：
  gauge 合计必须 == 已分配 + delta 且 delta 不可为负（ChainAllocationMismatch 实测）。
  v7 的处理：不强投 → 明确日志后跳过；强投 → 保持链级总额不变、整体改投目标池
  （delta=0、gauge 金额 = 已分配额，已实测模拟通过）。②防崩安全网：每个地址的处理
  整体兜底捕获，单个地址任何异常只记录跳过、绝不中断整批，汇总写 CSV 也单独兜底。
- LP 奖励领取（v6 新增）：LP 质押在 gauge 的排放（AERO）走 gauge.earned(地址) 读取、
  gauge.claimEmissions(地址, 地址) 本人领取（合约 NotAuthorized 校验：只能领自己的，
  或经 approveForClaim 授权的代领）；链上 EmissionsClaimed 事件与官方路径一致。
  发送后轮询钱包 AERO 到账确认，超时同样记「待复核」。
未完成项追加到 aero_allocate_failed.csv。
"""

import csv
import os
import random
import sys
import time
from datetime import datetime, timezone

try:
    from web3 import Web3
    from web3.exceptions import ContractLogicError
    from eth_abi import encode as abi_encode
except ImportError:
    print("需要 web3:  pip install web3")
    sys.exit(1)

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
    QWidget,
)

# ---------- 已链上核实的地址（Base） ----------
DEFAULT_RPC = "https://mainnet.base.org"
BASE_CHAIN_ID = 8453
ALLOCATOR = "0x49d7d4f17ec56ef8fa04e464af5d1a4942cc31e6"
VOTING_ESCROW = "0xbf7977e1521e9a3032bf7243ee4712f311f13915"
DEFAULT_POOL = "0xabb3fb6659e05847631896cb87a6d1b8bc0c6d8c"  # WETH/cbBTC 池
LEAF_VOTER = "0x382409fad8503fbcdbb27a4211551fa03e884078"
FACTORY_REGISTRY = "0x7b2a2c12dc5ea2a31455952a05031c3e4bb28f3e"
COOLDOWN_SECONDS = 47 * 3600
ALLOC_SELECTOR = "0xf02e634e"  # allocate(...)，已用样本逐字节验证

# web3 的 contract(address=) 只接受 EIP-55 校验和地址，统一在此规范化
ALLOCATOR = Web3.to_checksum_address(ALLOCATOR)
VOTING_ESCROW = Web3.to_checksum_address(VOTING_ESCROW)
DEFAULT_POOL = Web3.to_checksum_address(DEFAULT_POOL)
LEAF_VOTER = Web3.to_checksum_address(LEAF_VOTER)
FACTORY_REGISTRY = Web3.to_checksum_address(FACTORY_REGISTRY)

ALLOC_ABI = [
    {"inputs": [
        {"name": "_tokenId", "type": "uint256"},
        {"components": [
            {"name": "chainId", "type": "uint256"},
            {"name": "delta", "type": "uint128"},
            {"name": "gasLimit", "type": "uint256"},
            {"name": "value", "type": "uint256"}],
         "name": "_chainDispatches", "type": "tuple[]"},
        {"components": [
            {"name": "chainId", "type": "uint256"},
            {"name": "gasLimit", "type": "uint256"},
            {"name": "value", "type": "uint256"},
            {"components": [
                {"name": "gauge", "type": "address"},
                {"name": "allocated", "type": "uint128"},
                {"name": "data", "type": "bytes"}],
             "name": "gauges", "type": "tuple[]"}],
         "name": "_gaugeDispatches", "type": "tuple[]"},
        {"name": "_refundRecipient", "type": "address"}],
     "name": "allocate", "outputs": [], "stateMutability": "nonpayable", "type": "function"},
    {"inputs": [{"name": "_tokenId", "type": "uint256"}], "name": "tokenStates",
     "outputs": [{"name": "", "type": "uint128"}, {"name": "", "type": "uint48"},
                 {"name": "", "type": "uint48"}, {"name": "", "type": "bool"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_tokenId", "type": "uint256"}, {"name": "_chainId", "type": "uint256"}],
     "name": "allocationChainAmounts", "outputs": [{"name": "", "type": "uint128"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [
        {"name": "_tokenId", "type": "uint256"},
        {"components": [
            {"name": "chainId", "type": "uint256"},
            {"name": "gasLimit", "type": "uint256"},
            {"name": "value", "type": "uint256"},
            {"name": "recipient", "type": "address"},
            {"components": [
                {"name": "votingRewardsManager", "type": "address"},
                {"name": "maxCheckpoints", "type": "uint256"}],
             "name": "feeClaims", "type": "tuple[]"},
            {"components": [
                {"name": "votingRewardsManager", "type": "address"},
                {"name": "programId", "type": "uint256"},
                {"name": "maxCheckpoints", "type": "uint256"}],
             "name": "incentiveClaims", "type": "tuple[]"}],
         "name": "_claimRewardsParams", "type": "tuple[]"},
        {"name": "_refundRecipient", "type": "address"}],
     "name": "claimRewards", "outputs": [], "stateMutability": "payable", "type": "function"},
]
VE_ABI = [
    {"inputs": [{"name": "a", "type": "address"}], "name": "balanceOf",
     "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "a", "type": "address"}, {"name": "i", "type": "uint256"}],
     "name": "tokenOfOwnerByIndex", "outputs": [{"name": "", "type": "uint256"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "id", "type": "uint256"}], "name": "balanceOfNFT",
     "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
]
LEAF_ABI = [
    {"inputs": [{"name": "_tokenId", "type": "uint256"}], "name": "allocatedGauges",
     "outputs": [{"name": "", "type": "address[]"}], "stateMutability": "view", "type": "function"},
]
FR_ABI = [
    {"inputs": [{"name": "_gauge", "type": "address"}], "name": "gaugeToRewards",
     "outputs": [{"name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_target", "type": "address"}], "name": "targetToGauge",
     "outputs": [{"name": "", "type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "gaugeFactories",
     "outputs": [{"name": "", "type": "address[]"}], "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_factory", "type": "address"}], "name": "factoryToGauges",
     "outputs": [{"name": "", "type": "address[]"}], "stateMutability": "view", "type": "function"},
]
MGR_ABI = [
    {"inputs": [{"name": "_tokenId", "type": "uint256"}, {"name": "_maxCheckpoints", "type": "uint256"}],
     "name": "earnedFees", "outputs": [{"name": "", "type": "uint256"}, {"name": "", "type": "uint256"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_tokenId", "type": "uint256"}, {"name": "_programId", "type": "uint256"},
                {"name": "_maxCheckpoints", "type": "uint256"}],
     "name": "earnedIncentives", "outputs": [{"name": "", "type": "uint256"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "incentiveCount", "outputs": [{"name": "", "type": "uint256"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_programId", "type": "uint256"}], "name": "incentive",
     "outputs": [{"name": "", "type": "tuple", "components": [
         {"name": "token", "type": "address"}, {"name": "totalReward", "type": "uint256"},
         {"name": "rate", "type": "uint256"}, {"name": "startTime", "type": "uint256"},
         {"name": "endTime", "type": "uint256"}, {"name": "creator", "type": "address"}]}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "MAX_CHECKPOINT_ITERATIONS", "outputs": [{"name": "", "type": "uint256"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "token0", "outputs": [{"name": "", "type": "address"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "token1", "outputs": [{"name": "", "type": "address"}],
     "stateMutability": "view", "type": "function"},
    {"inputs": [{"name": "_tokenId", "type": "uint256"}], "name": "userRewardCheckpointIndex",
     "outputs": [{"name": "", "type": "uint256"}], "stateMutability": "view", "type": "function"},
]
# Multicall3（Base 主网规范地址）：领取全集扫描用它把几百个管理器的只读调用打包成几次请求
MC3_ADDR = Web3.to_checksum_address("0xcA11bde05977b3631167028862bE2a173976CA11")
MC3_ABI = [
    {"inputs": [{"components": [
        {"name": "target", "type": "address"}, {"name": "allowFailure", "type": "bool"},
        {"name": "callData", "type": "bytes"}], "name": "calls", "type": "tuple[]"}],
     "name": "aggregate3",
     "outputs": [{"components": [
         {"name": "success", "type": "bool"}, {"name": "returnData", "type": "bytes"}],
         "name": "", "type": "tuple[]"}], "stateMutability": "view", "type": "function"},
]
ERC20_MIN_ABI = [
    {"inputs": [], "name": "symbol", "outputs": [{"name": "", "type": "string"}],
     "stateMutability": "view", "type": "function"},
]

# ---------- 组 LP / LP 奖励（与 aero_lp_qt_v6 同一套地址与逻辑） ----------
AERO_TOKEN = Web3.to_checksum_address("0x3f5bF3EdAc59d650D8fDf9657a71F2f904A3a4Ee")   # 新 AERO（池 token0）
USDC_TOKEN = Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
LP_POOL = Web3.to_checksum_address("0xF634058dC94e6BF8e828E27621320C423bC8B18E")      # 全范围 Basic 池
LP_FACTORY = Web3.to_checksum_address("0x8E6a9FCd1d638CC760Ffba397605Fe3355dE76D2")
LP_GAUGE = Web3.to_checksum_address("0xd424BA8ca9d4E278753DE76651a0095451e65cD1")
META_ROUTER = Web3.to_checksum_address("0x0fEf9e88A7b76BCDBF451780C6774FE32965Ee98")
MAX_U256 = 2 ** 256 - 1
CMD_ADD_LIQUIDITY, CMD_STAKE_GAUGE = 0x22, 0x29

LP_ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "allowance", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "o", "type": "address"}, {"name": "s", "type": "address"}],
     "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "approve", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "s", "type": "address"}, {"name": "v", "type": "uint256"}],
     "outputs": [{"name": "", "type": "bool"}]},
]
LP_POOL_ABI = [
    {"name": "getReserves", "type": "function", "stateMutability": "view", "inputs": [],
     "outputs": [{"name": "r0", "type": "uint256"}, {"name": "r1", "type": "uint256"},
                 {"name": "ts", "type": "uint256"}]},
    {"name": "totalSupply", "type": "function", "stateMutability": "view", "inputs": [],
     "outputs": [{"name": "", "type": "uint256"}]},
]
LP_GAUGE_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "earned", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "deferredEmissions", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "a", "type": "address"}], "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "claimEmissions", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name": "account", "type": "address"}, {"name": "recipient", "type": "address"}],
     "outputs": []},
]
LP_ROUTER_ABI = [
    {"name": "execute", "type": "function", "stateMutability": "payable",
     "inputs": [{"name": "commands", "type": "bytes"}, {"name": "inputs", "type": "bytes[]"},
                {"name": "deadline", "type": "uint256"}], "outputs": []},
]


class LpPlanner:
    """组 LP 规划（低边逻辑）：价值低的一边定额，另一边按池储备比例配量；不换币。"""

    def __init__(self, w3):
        self.w3 = w3
        self.pool = w3.eth.contract(address=LP_POOL, abi=LP_POOL_ABI)

    def reserves(self):
        r0, r1, _ = self.pool.functions.getReserves().call()
        return r0, r1

    @staticmethod
    def trim(spend_a, spend_u, r_a, r_u):
        if spend_a * r_u <= spend_u * r_a:
            return spend_a, spend_a * r_u // r_a
        return spend_u * r_a // r_u, spend_u

    def plan(self, bal_a, bal_u, min_deploy_usd, slip_bps):
        r_a, r_u = self.reserves()
        price = (r_u / 1e6) / (r_a / 1e18)          # 1 AERO = price USDC
        val_a = bal_a / 1e18 * price
        val_u = bal_u / 1e6
        total = val_a + val_u
        p = {"r_a": r_a, "r_u": r_u, "price": price, "total_usd": total,
             "skip": None}
        if bal_a <= 0 or bal_u <= 0:
            have = "AERO" if bal_a > 0 else ("USDC" if bal_u > 0 else "两种代币")
            p["skip"] = f"只有 {have}（另一边为 0），按低边逻辑不组 LP"
            return p
        use_a, use_u = self.trim(bal_a, bal_u, r_a, r_u)
        paired_usd = use_a / 1e18 * price + use_u / 1e6
        if paired_usd < min_deploy_usd:
            p["skip"] = f"按低边可入池 ${paired_usd:.2f} < 最小入池 ${min_deploy_usd}"
            return p
        slip = 10000 - slip_bps
        supply = self.pool.functions.totalSupply().call()
        p.update({"spend_a": use_a, "spend_u": use_u,
                  "use_a": use_a, "use_u": use_u,
                  "min_a": use_a * slip // 10000, "min_u": use_u * slip // 10000,
                  "exp_lp": supply * use_a // r_a if r_a else 0,
                  "paired_usd": paired_usd,
                  "left_a": bal_a - use_a, "left_u": bal_u - use_u,
                  "post_ra": r_a, "post_ru": r_u})
        return p


def encode_lp_inputs(plan):
    """按官方手动 tx 的结构拼 execute 的 (commands, inputs)：只组 LP + 质押，无 swap。"""
    cmds, inputs = [], []
    add_blob = abi_encode(
        ["(address,address,address,bool,(uint8,uint256),(uint8,uint256),bool,bool,uint256,uint256,address,uint256)"],
        [(LP_FACTORY, AERO_TOKEN, USDC_TOKEN, False,
          (0, plan["spend_a"]), (0, plan["spend_u"]), True, True,
          plan["min_a"], plan["min_u"], META_ROUTER, 0)])
    cmds.append(CMD_ADD_LIQUIDITY)
    inputs.append(add_blob)
    payload = abi_encode(["(uint8,uint256)", "bool"], [(1, 1_000_000), False])  # Pips 100% 质押
    stake_blob = abi_encode(["address", "bytes"], [LP_GAUGE, payload])
    cmds.append(CMD_STAKE_GAUGE)
    inputs.append(stake_blob)
    return bytes(cmds), inputs


def load_keys(path):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key = line.split("|")[0].strip()
            if not key.startswith("0x"):
                key = "0x" + key
            out.append((ln, key))
    return out


def find_vote_txt():
    """私钥文件固定为 vote.txt：优先脚本同目录，其次当前工作目录。"""
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "vote.txt"), os.path.join(os.getcwd(), "vote.txt")):
        if os.path.exists(cand):
            return cand
    return None


def fmt_ts(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _comp(entry, key, idx):
    return entry[key] if isinstance(entry, dict) else entry[idx]


def parse_allocate_inputdata(raw):
    """解析一笔 allocate 的 inputdata，返回 (tokenId, [(池地址, 金额), ...])。
    失败抛 ValueError（带中文原因）。"""
    s = "".join(raw.split()).lower()
    if s.startswith("0x"):
        s = s[2:]
    if len(s) < 8:
        raise ValueError("内容太短，不像 inputdata")
    if "0x" + s[:8] != ALLOC_SELECTOR:
        raise ValueError(f"函数选择器是 0x{s[:8]}，不是 allocate 的 {ALLOC_SELECTOR}——请粘贴一笔「投票/分配」交易的 inputdata")
    try:
        data = bytes.fromhex(s)
    except ValueError:
        raise ValueError("不是合法的十六进制字符串")
    w3 = Web3()
    contract = w3.eth.contract(address=ALLOCATOR, abi=ALLOC_ABI)
    try:
        _fn, params = contract.decode_function_input(data)
    except Exception as e:
        raise ValueError(f"解码失败: {str(e)[:120]}")
    pools = []
    for entry in params["_gaugeDispatches"]:
        gauges = _comp(entry, "gauges", 3)
        for g in gauges:
            addr = _comp(g, "gauge", 0)
            amt = _comp(g, "allocated", 1)
            pools.append((Web3.to_checksum_address(addr), amt))
    if not pools:
        raise ValueError("解码成功但里面没有任何目标池")
    return params["_tokenId"], pools


class Worker(QThread):
    log = pyqtSignal(str)
    finished_all = pyqtSignal()

    def __init__(self, mode, execute, keys, pool, force, iv_min, iv_max, gas_limit=0,
                 min_deploy_usd=2.0, slip_bps=50, min_alloc=10.0):
        super().__init__()
        self.mode = mode            # "allocate" | "claim" | "lp" | "lpclaim"
        self.execute = execute
        self.keys = keys            # [(行号, 私钥)]（顺序可能已打乱）
        self.pool = pool
        self.force = force
        self.iv_min = iv_min        # 地址间隔随机区间（秒）
        self.iv_max = iv_max
        self.gas_limit = gas_limit  # 0 = 自动估算
        self.min_deploy_usd = min_deploy_usd  # 组 LP：最小入池金额（美元）
        self.slip_bps = slip_bps              # 组 LP：滑点（基点）
        self.min_alloc = min_alloc            # 分配：可分配额小于此值（AERO）跳过，0 = 不启用
        self.lp_ctx = None          # 组 LP / LP 奖励模式的合约组，run() 里构建
        self._mgr_universe = None   # 领取全集扫描的奖励管理器清单 [(地址, max_cp)]，每批只枚举一次
        self._mgr_meta = {}         # 管理器元信息缓存 {地址: (incentiveCount, token0, token1)}，整批共用
        self._stop = False
        self.results = []

    def stop(self):
        self._stop = True

    # ---------- 基础工具 ----------
    def send_tx(self, w3, key, fn):
        acct = w3.eth.account.from_key(key)
        params = {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
            "chainId": 8453,
        }
        manual = bool(self.gas_limit)
        if manual:
            params["gas"] = int(self.gas_limit)
        try:
            tx = fn.build_transaction(params)
            if not manual:
                if "gas" in tx:
                    tx["gas"] = int(tx["gas"] * 1.25) + 21000
                else:
                    tx["gas"] = int(w3.eth.estimate_gas(tx) * 1.25) + 21000
        except Exception as e:
            if "gas" in str(e).lower():
                raise Exception(f"{str(e)[:140]}（提示：这家 RPC 的自动估算会失败，去界面 Gas 框填手动值，如 2000000，再重试）")
            raise
        signed = w3.eth.account.sign_transaction(tx, key)
        raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
        txh = w3.eth.send_raw_transaction(raw)
        rcpt = w3.eth.wait_for_transaction_receipt(txh, timeout=300)
        return txh.hex(), rcpt.status == 1

    @staticmethod
    def simulate(fn, owner):
        try:
            fn.call({"from": owner})
            return True, ""
        except ContractLogicError as e:
            return False, str(e)[:160]
        except Exception as e:
            return False, str(e)[:160]

    @staticmethod
    def read_retry(fn, want, tries=6, wait=1.5):
        last = None
        for _ in range(tries):
            last = fn()
            if last == want:
                return last
            time.sleep(wait)
        return last

    def enum_token_ids(self, ve, owner):
        n = ve.functions.balanceOf(owner).call()
        return [ve.functions.tokenOfOwnerByIndex(owner, i).call() for i in range(n)]

    # ---------- 主流程 ----------
    def run(self):
        w3 = Web3(Web3.HTTPProvider(DEFAULT_RPC, request_kwargs={"timeout": 30}))
        if not w3.is_connected():
            self.log.emit("RPC 连接失败，请稍后重试")
            self.finished_all.emit()
            return
        alloc = w3.eth.contract(address=ALLOCATOR, abi=ALLOC_ABI)
        ve = w3.eth.contract(address=VOTING_ESCROW, abi=VE_ABI)
        if self.mode in ("lp", "lpclaim"):
            self.lp_ctx = (
                w3.eth.contract(address=AERO_TOKEN, abi=LP_ERC20_ABI),
                w3.eth.contract(address=USDC_TOKEN, abi=LP_ERC20_ABI),
                w3.eth.contract(address=LP_GAUGE, abi=LP_GAUGE_ABI),
                w3.eth.contract(address=META_ROUTER, abi=LP_ROUTER_ABI),
                LpPlanner(w3),
            )
        total = len(self.keys)
        for idx, (ln, key) in enumerate(self.keys):
            if self._stop:
                self.log.emit("已停止（未处理的地址未动）")
                break
            try:
                owner = w3.eth.account.from_key(key).address
            except Exception as e:
                self.log.emit(f"[第{ln}行] 私钥无效: {str(e)[:80]}")
                continue
            self.log.emit(f"\n=== [{idx+1}/{total}] {owner}（第{ln}行）===")
            # 安全网：单个地址的任何未预期异常都在这里兜住、记录并跳过——
            # 绝不能让异常逃出 QThread.run()（PyQt 会把逃逸异常当致命错误 abort 整个进程，
            # 2026-11-09 v6 就因此整批崩溃过一次）
            try:
                if self.mode == "lp":
                    self.do_lp(w3, key, owner)
                elif self.mode == "lpclaim":
                    self.do_lp_claim(w3, key, owner)
                else:
                    try:
                        token_ids = self.enum_token_ids(ve, owner)
                    except Exception as e:
                        self.log.emit(f"  枚举 sAERO 失败: {str(e)[:120]}")
                        self.results.append((owner, "-", 0, f"枚举失败: {str(e)[:100]}"))
                        token_ids = None
                    if token_ids is not None:
                        self.log.emit(f"  sAERO 仓位 {len(token_ids)} 个: {token_ids if token_ids else ''}")
                        if self.mode == "allocate":
                            self.do_allocate(w3, alloc, ve, key, owner, token_ids)
                        else:
                            self.do_claim(w3, alloc, ve, key, owner, token_ids)
            except Exception as e:
                self.log.emit(f"  ⚠ 本地址处理异常（已跳过，不影响后续地址）: {str(e)[:140]}")
                self.results.append((owner, "-", 0, f"处理异常: {str(e)[:100]}"))
            if self._stop:
                self.log.emit("已停止")
                break
            if idx < total - 1 and self.iv_max > 0:
                time.sleep(random.uniform(self.iv_min, self.iv_max))
        try:
            self.finish()
        except Exception as e:
            self.log.emit(f"汇总/写 CSV 异常（不影响已完成的交易）: {str(e)[:120]}")
        self.finished_all.emit()

    def finish(self):
        self.log.emit("\n===== 汇总 =====")
        bad = [r for r in self.results if any(k in r[3] for k in ("失败", "未通过", "不符"))]
        for owner, tid, amt, note in self.results:
            self.log.emit(f"{owner} | tokenId {tid} | {amt} | {note}")
        if bad:
            out = "aero_allocate_failed.csv"
            exists = os.path.exists(out)
            with open(out, "a", newline="", encoding="utf-8") as f:
                wcsv = csv.writer(f)
                if not exists:
                    wcsv.writerow(["address", "tokenId", "amount", "note"])
                for r in bad:
                    wcsv.writerow(r)
            self.log.emit(f"未完成 {len(bad)} 项已追加到 {out}")
        self.log.emit("全部完成。" if self.execute else "试运行完成（未发任何交易）。")

    # ---------- 分配 ----------
    def do_allocate(self, w3, alloc, ve, key, owner, token_ids):
        leaf = w3.eth.contract(address=LEAF_VOTER, abi=LEAF_ABI)
        now = int(time.time())
        for tid in token_ids:
            if self._stop:
                return
            try:
                amount = ve.functions.balanceOfNFT(tid).call()
                current = alloc.functions.allocationChainAmounts(tid, BASE_CHAIN_ID).call()
                state = alloc.functions.tokenStates(tid).call()
                last_ts = state[2]
            except Exception as e:
                self.log.emit(f"  tokenId {tid}: 读取状态失败 {str(e)[:100]}")
                self.results.append((owner, tid, 0, f"读取失败: {str(e)[:100]}"))
                continue
            cool_note = ""
            if last_ts:
                until = last_ts + COOLDOWN_SECONDS
                cool_note = (f" | 上次分配 {fmt_ts(last_ts)}，冷却约至 {fmt_ts(until)}"
                             + ("（已过）" if until <= now else "（未到期）"))
            self.log.emit(f"  tokenId {tid}: 可分配 {amount/1e18:.6f} | 当前链级已分配 {current/1e18:.6f}{cool_note}")
            if amount == 0:
                self.results.append((owner, tid, 0, "余额为 0，跳过"))
                continue
            if self.min_alloc > 0 and amount < int(self.min_alloc * 1e18):
                self.results.append((owner, tid, amount / 1e18,
                                     f"可分配额小于最小分配额 {self.min_alloc:g} AERO，跳过"))
                self.log.emit(f"    可分配额 {amount/1e18:.6f} < 最小分配额 {self.min_alloc:g} AERO，跳过")
                continue
            # 跳过判断要看「投在哪个池」：只有已全额且全部在目标池，才算真的投过了；
            # 已全额但在别的池 = 还没执行本次目标，必须整体改投（不需要强投）
            try:
                gauges_now = [Web3.to_checksum_address(g)
                              for g in leaf.functions.allocatedGauges(tid).call()]
            except Exception as e:
                self.log.emit(f"  tokenId {tid}: 读当前分配池失败 {str(e)[:100]}")
                self.results.append((owner, tid, 0, f"读分配池失败: {str(e)[:100]}"))
                continue
            on_target_only = len(gauges_now) == 1 and gauges_now[0] == self.pool
            over = current - amount if current > amount else 0
            if over:
                self.log.emit(f"    ⚠ 链级已分配比当前余额多 {over/1e18:.6f}（部分 sAERO 可能已被转出/存入 Autopilot 等）；"
                              "合约校验 gauge 合计必须 == 已分配 + delta、delta 不可为负，allocate 无法调减总额")
            if current >= amount and on_target_only and not self.force:
                note = "已全额分配在目标池，跳过（勾选强投可重投）"
                self.results.append((owner, tid, amount / 1e18, note))
                self.log.emit("    " + note)
                continue
            if current >= amount:
                # 已全额/超额：链级总额不变，整体改投目标池（在别的池时不勾强投也执行；
                # 已在目标池而走到这里 = 强投重投）
                delta = 0
                target_total = current
                if not on_target_only:
                    where = ", ".join(g[:10] + "…" for g in gauges_now) or "无"
                    self.log.emit(f"    当前分配在其他池（{where}），将整体改投目标池（总额不变）")
            else:
                delta = amount - current
                target_total = amount
                if current > 0 and not on_target_only:
                    self.log.emit("    当前分配在其他池，将一并改投目标池并补足全额")
            try:
                fn = alloc.functions.allocate(
                    tid,
                    [(BASE_CHAIN_ID, delta, 0, 0)],
                    [(BASE_CHAIN_ID, 0, 0, [(self.pool, target_total, b"")])],
                    owner,
                )
            except Exception as e:
                self.log.emit(f"    构造 allocate 交易失败（已跳过该仓位）: {str(e)[:120]}")
                self.results.append((owner, tid, amount / 1e18, f"构造失败: {str(e)[:100]}"))
                continue
            ok_sim, err = self.simulate(fn, owner)
            if not ok_sim:
                self.log.emit(f"    模拟未通过（多半是冷却未到）: {err}")
                self.results.append((owner, tid, amount / 1e18, f"模拟未通过: {err}"))
                continue
            if not self.execute:
                if current >= amount:
                    verb = "重投" if on_target_only else "改投"
                    self.log.emit(f"    [试运行] 模拟通过 —— 将把已分配的 {target_total/1e18:.6f} 整体{verb}目标池（链级总额不变）")
                else:
                    self.log.emit(f"    [试运行] 模拟通过 —— 将把 {amount/1e18:.6f} 全额投给目标池（delta={delta/1e18:.6f}）")
                self.results.append((owner, tid, amount / 1e18, "dry-run 可分配"))
                continue
            try:
                txh, ok_tx = self.send_tx(w3, key, fn)
                self.log.emit(f"    allocate 已发送 tx={txh} status={'成功' if ok_tx else '失败'}")
                after = self.read_retry(
                    lambda: alloc.functions.allocationChainAmounts(tid, BASE_CHAIN_ID).call(), target_total)
                if ok_tx and after == target_total:
                    self.log.emit("    ✓ 分配已生效")
                    self.results.append((owner, tid, amount / 1e18, "已分配"))
                else:
                    self.results.append((owner, tid, amount / 1e18, f"tx 后链级分配额={after/1e18:.6f}，与目标不符"))
            except Exception as e:
                self.results.append((owner, tid, amount / 1e18, f"发送失败: {str(e)[:120]}"))

    # ---------- 领取 ----------
    # ---------- 领取全集扫描（v11） ----------
    # 背景：LeafVoter.allocatedGauges 只返回仓位「当前」分配的池。仓位以前投过的池里
    # 累积的手续费/激励不随分配迁移，v10 及以前只扫现池 → 历史池奖励永远领不到。
    # v11 改为：枚举 FactoryRegistry 全部 gauge→奖励管理器（全集），逐个筛查该仓位
    # 是否有待领（手续费 >0 或检查点索引 >0 说明有过分配历史），命中的再逐 program
    # 查激励，最后全部拼进同一笔 claimRewards。全集枚举每批只做一次并缓存。
    @staticmethod
    def _fn_calldata(fn):
        try:
            return fn._encode_transaction_data()
        except Exception:
            return fn.w3.eth.contract(address=fn.address, abi=[fn.abi]).encode_abi(
                fn.fn_name, args=list(fn.args))

    def _batch_fns(self, w3, fns):
        """批量执行一组 view 调用（输出均为扁平类型）。优先 Multicall3 打包
        （250 个一包、allowFailure），整体失败时退回逐个 .call()。返回与 fns
        等长的列表，元素为解码后的元组，失败项为 None。"""
        if not fns:
            return []
        mc = w3.eth.contract(address=MC3_ADDR, abi=MC3_ABI)
        try:
            out = []
            for i in range(0, len(fns), 250):
                chunk = fns[i:i + 250]
                req = [(fn.address, True, self._fn_calldata(fn)) for fn in chunk]
                res = mc.functions.aggregate3(req).call()
                for fn, item in zip(chunk, res):
                    ok, data = item[0], item[1]
                    if not ok or not data:
                        out.append(None)
                        continue
                    types = [o["type"] for o in fn.abi["outputs"]]
                    try:
                        vals = list(w3.codec.decode(types, data))
                        # eth_abi 解出的 address 是小写，web3 建合约只认 EIP-55 校验和地址，必须转
                        vals = [Web3.to_checksum_address(v) if t == "address" else v
                                for t, v in zip(types, vals)]
                        out.append(tuple(vals))
                    except Exception:
                        out.append(None)
            return out
        except Exception:
            out = []
            for fn in fns:
                try:
                    out.append(tuple(fn.call()))
                except Exception:
                    out.append(None)
            return out

    def _manager_universe(self, w3):
        """全部奖励管理器 [(地址, max_cp)]，每批运行只枚举一次。枚举失败返回 []，
        调用方会退回「只扫当前池」的旧行为并打日志。"""
        if self._mgr_universe is not None:
            return self._mgr_universe
        freg = w3.eth.contract(address=FACTORY_REGISTRY, abi=FR_ABI)
        try:
            gauges = []
            for fac in freg.functions.gaugeFactories().call():
                gauges.extend(freg.functions.factoryToGauges(fac).call())
            fns = [freg.functions.gaugeToRewards(g) for g in gauges]
            res = self._batch_fns(w3, fns)
            mgrs, seen = [], set()
            for r in res:
                if r and int(r[0], 16) != 0 and r[0] not in seen:
                    seen.add(r[0])
                    mgrs.append(r[0])
            fns = [w3.eth.contract(address=a, abi=MGR_ABI).functions.MAX_CHECKPOINT_ITERATIONS()
                   for a in mgrs]
            res = self._batch_fns(w3, fns)
            universe = []
            for a, r in zip(mgrs, res):
                universe.append((a, r[0] if r else 255))
            self._mgr_universe = universe
            self.log.emit(f"  领取全集扫描：已枚举全部奖励管理器 {len(universe)} 个"
                          f"（含当前池与所有历史池）")
        except Exception as e:
            self.log.emit(f"  领取全集枚举失败（退回只扫当前池）: {str(e)[:100]}")
            self._mgr_universe = []
        return self._mgr_universe

    def do_claim(self, w3, alloc, ve, key, owner, token_ids):
        leaf = w3.eth.contract(address=LEAF_VOTER, abi=LEAF_ABI)
        freg = w3.eth.contract(address=FACTORY_REGISTRY, abi=FR_ABI)
        sym_cache = {}

        def sym(addr):
            if addr not in sym_cache:
                try:
                    sym_cache[addr] = w3.eth.contract(address=addr, abi=ERC20_MIN_ABI).functions.symbol().call()
                except Exception:
                    sym_cache[addr] = addr[:10] + "…"
            return sym_cache[addr]

        universe = self._manager_universe(w3)
        universe_map = dict(universe)

        def scan(tid, only_mgrs=None):
            """扫一个仓位在全部（或 only_mgrs 指定的）奖励管理器上的待领奖励。
            返回 (fee_claims, inc_claims, desc, total_amount)。
            候选 = 当前池管理器（必扫）∪ 全集中「手续费>0 或检查点索引>0」的管理器
            （后者说明该仓位曾在那个池分配过、奖励还留在那里）。
            v12 提速：候选的 incentiveCount/token0/token1 按管理器整批缓存只查一次；
            earnedIncentives 全部 Multicall3 批量读（programId 由协议顺序分配
            1..incentiveCount，源码核实无缺口），批量失败的个别项逐个补读不漏。"""
            fee_claims, inc_claims, desc = [], [], []
            total = 0
            fees_map = {}
            if only_mgrs is not None:
                cand = [(a, universe_map.get(a, 255)) for a in only_mgrs]
            else:
                cur_mgrs = set()
                try:
                    for g in leaf.functions.allocatedGauges(tid).call():
                        try:
                            ma = freg.functions.gaugeToRewards(g).call()
                            if int(ma, 16) == 0:
                                ga = freg.functions.targetToGauge(g).call()
                                if int(ga, 16):
                                    ma = freg.functions.gaugeToRewards(ga).call()
                            if int(ma, 16) != 0:
                                cur_mgrs.add(ma)
                        except Exception:
                            pass
                except Exception:
                    pass
                fns_fees, fns_idx = [], []
                for a, mcp in universe:
                    mc = w3.eth.contract(address=a, abi=MGR_ABI)
                    fns_fees.append(mc.functions.earnedFees(tid, mcp))
                    fns_idx.append(mc.functions.userRewardCheckpointIndex(tid))
                res_fees = self._batch_fns(w3, fns_fees)
                res_idx = self._batch_fns(w3, fns_idx)
                cand_map = {}
                for (a, mcp), rf, ri in zip(universe, res_fees, res_idx):
                    if (rf is not None and (rf[0] or rf[1])) or (ri is not None and ri[0] > 0):
                        cand_map[a] = mcp
                        if rf is not None:
                            fees_map[a] = (rf[0], rf[1])
                for a in cur_mgrs:
                    if a not in cand_map:
                        cand_map[a] = universe_map.get(a, 255)
                cand = list(cand_map.items())
            # 候选管理器元信息：整批只查一次（后续仓位直接命中缓存）
            need_meta = [a for a, _ in cand if a not in self._mgr_meta]
            if need_meta:
                fns = []
                for a in need_meta:
                    mc = w3.eth.contract(address=a, abi=MGR_ABI)
                    fns += [mc.functions.incentiveCount(), mc.functions.token0(),
                            mc.functions.token1()]
                res = self._batch_fns(w3, fns)
                for i, a in enumerate(need_meta):
                    rc, r0, r1 = res[3 * i], res[3 * i + 1], res[3 * i + 2]
                    self._mgr_meta[a] = (rc[0] if rc else 0,
                                         r0[0] if r0 else None,
                                         r1[0] if r1 else None)
            if only_mgrs is not None:  # 复核路径：手续费也批量读
                fns = [w3.eth.contract(address=a, abi=MGR_ABI).functions.earnedFees(tid, mcp)
                       for a, mcp in cand]
                for (a, mcp), r in zip(cand, self._batch_fns(w3, fns)):
                    if r is not None:
                        fees_map[a] = (r[0], r[1])
            # 全部候选的 earnedIncentives 一次批量读；失败项逐个补读
            pairs = []
            for a, mcp in cand:
                for pid in range(1, self._mgr_meta.get(a, (0,))[0] + 1):
                    pairs.append((a, pid, mcp))
            earned_map = {}
            if pairs:
                fns = [w3.eth.contract(address=a, abi=MGR_ABI).functions.earnedIncentives(tid, pid, mcp)
                       for a, pid, mcp in pairs]
                res = self._batch_fns(w3, fns)
                retry = []
                for (a, pid, mcp), r in zip(pairs, res):
                    if r is not None:
                        earned_map[(a, pid)] = r[0]
                    else:
                        retry.append((a, pid, mcp))
                for a, pid, mcp in retry:
                    try:
                        earned_map[(a, pid)] = w3.eth.contract(
                            address=a, abi=MGR_ABI).functions.earnedIncentives(tid, pid, mcp).call()
                    except Exception:
                        pass
            for mgr_addr, max_cp in cand:
                try:
                    if mgr_addr in fees_map:
                        f0, f1 = fees_map[mgr_addr]
                    else:
                        f0, f1 = w3.eth.contract(address=mgr_addr, abi=MGR_ABI).functions.earnedFees(tid, max_cp).call()
                    tag = f"管理器 {mgr_addr[:10]}…"
                    cnt, t0, t1 = self._mgr_meta.get(mgr_addr, (0, None, None))
                    if f0 or f1:
                        fee_claims.append((mgr_addr, max_cp))
                        total += f0 + f1
                        desc.append(f"手续费 {f0/1e18:.6f} {sym(t0) if t0 else '?'} + {f1/1e18:.6f} {sym(t1) if t1 else '?'}（{tag}）")
                    for pid in range(1, cnt + 1):
                        amt = earned_map.get((mgr_addr, pid), 0)
                        if amt > 0:
                            inc_claims.append((mgr_addr, pid, max_cp))
                            total += amt
                            desc.append(f"激励 program {pid}: {amt/1e18:.6f}（{tag}）")
                except Exception as e:
                    self.log.emit(f"  tokenId {tid} 管理器 {mgr_addr[:10]}…: 读待领奖励失败 {str(e)[:100]}")
            return fee_claims, inc_claims, desc, total

        for tid in token_ids:
            if self._stop:
                return
            fee_claims, inc_claims, desc, _total = scan(tid)
            if not fee_claims and not inc_claims:
                self.log.emit(f"  tokenId {tid}: 无可领奖励")
                self.results.append((owner, tid, 0, "领取-无可领奖励"))
                continue
            self.log.emit(f"  tokenId {tid} 可领: " + "；".join(desc))
            try:
                fn = alloc.functions.claimRewards(
                    tid, [(BASE_CHAIN_ID, 0, 0, owner, fee_claims, inc_claims)], owner)
            except Exception as e:
                self.log.emit(f"    构造 claimRewards 交易失败（已跳过该仓位）: {str(e)[:120]}")
                self.results.append((owner, tid, 0, f"领取-构造失败: {str(e)[:100]}"))
                continue
            ok_sim, err = self.simulate(fn, owner)
            if not ok_sim:
                self.log.emit(f"    模拟未通过: {err}")
                self.results.append((owner, tid, 0, f"领取-模拟未通过: {err}"))
                continue
            if not self.execute:
                self.log.emit("    [试运行] 模拟通过 —— 执行时将派发领取（奖励由叶子链处理后到账）")
                self.results.append((owner, tid, 0, "领取-dry-run 可领取"))
                continue
            n_items = len(fee_claims) + len(inc_claims)
            if self.gas_limit and n_items > 8:
                self.log.emit(f"    ⚠ 本次共 {n_items} 项 claim：多项领取一笔可需数百万 gas，"
                              f"手动 Gas={self.gas_limit} 可能不够（会整笔失败），建议改自动（填 0）")
            try:
                txh, ok_tx = self.send_tx(w3, key, fn)
                self.log.emit(f"    claimRewards 已发送 tx={txh} status={'成功' if ok_tx else '失败'}")
                if not ok_tx:
                    self.results.append((owner, tid, 0, "领取-tx 失败"))
                    continue
                claimed_mgrs = {a for a, _ in fee_claims} | {a for a, _, _ in inc_claims}
                left = None
                for _wait in range(6):  # 叶子处理异步：每 5 秒复核一次、最多 30 秒，归零即停（同链通常首轮即归零）
                    time.sleep(5)
                    _, _, _, left = scan(tid, only_mgrs=claimed_mgrs)
                    if left == 0:
                        break
                if left == 0:
                    self.log.emit("    ✓ 已复核：本次领取涉及的管理器手续费与激励全部归零")
                    self.results.append((owner, tid, 0, "已领取（复核归零）"))
                else:
                    self.log.emit(f"    ⚠ 复核仍剩约 {left/1e18:.6f} 未归零（叶子处理中或未领全，稍后重跑领取）")
                    self.results.append((owner, tid, 0, f"已派发，复核仍剩 {left/1e18:.4f}（稍后重跑领取确认）"))
            except Exception as e:
                self.results.append((owner, tid, 0, f"领取-发送失败: {str(e)[:120]}"))

    # ---------- 组 LP（低边 + 自动全额质押，与 aero_lp_qt_v6 逻辑一致） ----------
    def do_lp(self, w3, key, owner):
        aero_c, usdc_c, gauge_c, router_c, planner = self.lp_ctx
        try:
            bal_a = aero_c.functions.balanceOf(owner).call()
            bal_u = usdc_c.functions.balanceOf(owner).call()
            plan = planner.plan(bal_a, bal_u, self.min_deploy_usd, self.slip_bps)
        except Exception as e:
            self.log.emit(f"  组LP 读取/规划失败: {str(e)[:120]}")
            self.results.append((owner, "LP", 0, f"组LP-读取失败: {str(e)[:100]}"))
            return
        self.log.emit(f"  余额 AERO {bal_a/1e18:.4f} / USDC {bal_u/1e6:.2f}"
                      f"（AERO 价 ${plan['price']:.4f}，合计 ${plan['total_usd']:.2f}）")
        if plan["skip"]:
            self.log.emit(f"    跳过：{plan['skip']}")
            self.results.append((owner, "LP", 0, f"组LP-跳过: {plan['skip']}"))
            return
        self.log.emit(f"    按低边入池 ≈ AERO {plan['use_a']/1e18:.4f} + USDC {plan['use_u']/1e6:.2f}"
                      f"（约 ${plan['paired_usd']:.2f}），预计 LP {plan['exp_lp']/1e18:.6f} 并全额质押")
        self.log.emit(f"    多出留在钱包：AERO {plan['left_a']/1e18:.4f} / USDC {plan['left_u']/1e6:.2f}")
        if not self.execute:
            self.results.append((owner, "LP", round(plan["paired_usd"], 2), "组LP-dry-run 已规划"))
            return
        try:
            g_before = gauge_c.functions.balanceOf(owner).call()
        except Exception as e:
            self.results.append((owner, "LP", 0, f"组LP-读质押余额失败: {str(e)[:100]}"))
            return
        for tok_c, name, need in ((aero_c, "AERO", plan["spend_a"]),
                                  (usdc_c, "USDC", plan["spend_u"])):
            try:
                allow = tok_c.functions.allowance(owner, META_ROUTER).call()
                if allow < need:
                    self.log.emit(f"    授权 {name} → MetaRouter（无限额，一次性）…")
                    self.send_tx(w3, key, tok_c.functions.approve(META_ROUTER, MAX_U256))
                    confirmed = False
                    for _ in range(20):
                        time.sleep(2)
                        try:
                            allow = tok_c.functions.allowance(owner, META_ROUTER).call()
                        except Exception:
                            continue
                        if allow >= need:
                            confirmed = True
                            break
                    if not confirmed:
                        self.results.append((owner, "LP", 0, f"组LP-{name} 授权已发但 40 秒内链上未确认"))
                        return
                    self.log.emit(f"    {name} 授权已在链上确认")
            except Exception as e:
                self.results.append((owner, "LP", 0, f"组LP-授权失败: {str(e)[:100]}"))
                return
        cmds, inputs = encode_lp_inputs(plan)
        deadline = int(time.time()) + 1800
        fn = router_c.functions.execute(cmds, inputs, deadline)
        ok_sim, err = False, ""
        for attempt in range(6):
            ok_sim, err = self.simulate(fn, owner)
            if ok_sim:
                break
            if attempt < 5:
                self.log.emit(f"    execute 模拟第 {attempt + 1} 次未通过（多为 RPC 节点滞后），3 秒后重试…")
                time.sleep(3)
        if not ok_sim:
            self.results.append((owner, "LP", 0, f"组LP-模拟未通过: {err}"))
            return
        try:
            txh, ok_tx = self.send_tx(w3, key, fn)
        except Exception as e:
            self.results.append((owner, "LP", 0, f"组LP-发送失败: {str(e)[:120]}"))
            return
        self.log.emit(f"    execute 已发送 tx={txh} status={'成功' if ok_tx else '失败'}")
        if not ok_tx:
            self.results.append((owner, "LP", 0, "组LP-tx 失败"))
            return
        g_after = None
        for _ in range(20):
            try:
                cur = gauge_c.functions.balanceOf(owner).call()
            except Exception:
                cur = None
            if cur is not None and cur > g_before:
                g_after = cur
                break
            time.sleep(3)
        if g_after is not None:
            self.log.emit(f"    ✓ 已质押 LP {(g_after - g_before)/1e18:.6f}")
            self.results.append((owner, "LP", round(plan["paired_usd"], 2), "组LP-已质押"))
        else:
            self.log.emit("    ⚠ execute 已上链成功，但 60 秒内复核未读到 gauge 余额增加"
                          "（多为 RPC 滞后）——记为待复核，请勿当作失败重跑")
            self.results.append((owner, "LP", round(plan["paired_usd"], 2),
                                 f"组LP-已上链待复核 tx={txh}"))

    # ---------- LP 奖励领取（gauge 排放 claimEmissions，本人领取） ----------
    def do_lp_claim(self, w3, key, owner):
        aero_c, _usdc_c, gauge_c, _router_c, _planner = self.lp_ctx
        try:
            staked = gauge_c.functions.balanceOf(owner).call()
            earned = gauge_c.functions.earned(owner).call()
            deferred = gauge_c.functions.deferredEmissions(owner).call()
        except Exception as e:
            self.log.emit(f"  LP奖励 读取失败: {str(e)[:120]}")
            self.results.append((owner, "LP奖励", 0, f"LP奖励-读取失败: {str(e)[:100]}"))
            return
        self.log.emit(f"  质押 LP {staked/1e18:.6f} | 待领排放 {earned/1e18:.6f} AERO"
                      + (f" | 另有递延排放 {deferred/1e18:.6f}（本次领取不含）" if deferred else ""))
        if earned <= 0:
            self.log.emit("    无可领排放，跳过")
            self.results.append((owner, "LP奖励", 0, "LP奖励-无可领，跳过"))
            return
        fn = gauge_c.functions.claimEmissions(owner, owner)
        ok_sim, err = self.simulate(fn, owner)
        if not ok_sim:
            self.log.emit(f"    模拟未通过: {err}")
            self.results.append((owner, "LP奖励", earned / 1e18, f"LP奖励-模拟未通过: {err}"))
            return
        if not self.execute:
            self.log.emit("    [试运行] 模拟通过 —— 执行时将把排放领到本钱包")
            self.results.append((owner, "LP奖励", earned / 1e18, "LP奖励-dry-run 可领取"))
            return
        try:
            bal_before = aero_c.functions.balanceOf(owner).call()
        except Exception:
            bal_before = None
        try:
            txh, ok_tx = self.send_tx(w3, key, fn)
        except Exception as e:
            self.results.append((owner, "LP奖励", earned / 1e18, f"LP奖励-发送失败: {str(e)[:120]}"))
            return
        self.log.emit(f"    claimEmissions 已发送 tx={txh} status={'成功' if ok_tx else '失败'}")
        if not ok_tx:
            self.results.append((owner, "LP奖励", earned / 1e18, "LP奖励-tx 失败"))
            return
        got = None
        settled = False
        for _ in range(20):
            time.sleep(3)
            try:
                now_bal = aero_c.functions.balanceOf(owner).call()
                now_earned = gauge_c.functions.earned(owner).call()
            except Exception:
                continue
            if bal_before is not None and now_bal > bal_before:
                got = now_bal - bal_before
                break
            if now_earned < earned // 2:
                settled = True
                break
        if got is not None:
            self.log.emit(f"    ✓ 已到账 {got/1e18:.6f} AERO")
            self.results.append((owner, "LP奖励", got / 1e18, "LP奖励-已领取"))
        elif settled:
            self.log.emit("    ✓ 排放已结清（钱包余额增量未读到，可能与组 LP 等变动交叠）")
            self.results.append((owner, "LP奖励", earned / 1e18, "LP奖励-已领取（排放已结清）"))
        else:
            self.log.emit("    ⚠ 已上链成功，但 60 秒内未确认到账（多为 RPC 滞后）"
                          "——记为待复核，请勿当作失败重跑")
            self.results.append((owner, "LP奖励", earned / 1e18,
                                 f"LP奖励-已上链待复核 tx={txh}"))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Aero sAERO 批量分配 / 领取 + 组LP / LP奖励 v12")
        self.resize(1020, 680)
        self.worker = None
        self.target_pool = DEFAULT_POOL
        self._last_inputdata_key = ""
        self._inputdata_error = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # inputdata 粘贴框：粘贴后自动解析并替换目标池（与原版 vote_qt 一样，无需点按钮）
        row = QHBoxLayout()
        row.addWidget(QLabel("inputdata:"))
        self.inputdata_edit = QTextEdit()
        self.inputdata_edit.setPlaceholderText("粘贴一笔「投票/分配」交易的 inputdata（0x 开头），粘贴后自动解析并替换目标池；清空恢复默认池")
        self.inputdata_edit.setFixedHeight(56)
        row.addWidget(self.inputdata_edit, 1)
        layout.addLayout(row)

        # 按钮行：运行/执行 + 间隔 + 打乱/强投
        row = QHBoxLayout()
        self.btn_alloc_dry = QPushButton("分配・试运行")
        self.btn_alloc_dry.clicked.connect(lambda: self.start_task("allocate", False))
        row.addWidget(self.btn_alloc_dry)
        self.btn_alloc_exec = QPushButton("分配・执行")
        self.btn_alloc_exec.clicked.connect(lambda: self.start_task("allocate", True))
        row.addWidget(self.btn_alloc_exec)
        self.btn_claim_dry = QPushButton("领取・试运行")
        self.btn_claim_dry.clicked.connect(lambda: self.start_task("claim", False))
        row.addWidget(self.btn_claim_dry)
        self.btn_claim_exec = QPushButton("领取・执行")
        self.btn_claim_exec.clicked.connect(lambda: self.start_task("claim", True))
        row.addWidget(self.btn_claim_exec)
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_task)
        row.addWidget(self.btn_stop)
        row.addWidget(QLabel("间隔"))
        self.iv_min = QSpinBox()
        self.iv_min.setRange(0, 600)
        self.iv_min.setValue(1)
        row.addWidget(self.iv_min)
        row.addWidget(QLabel("~"))
        self.iv_max = QSpinBox()
        self.iv_max.setRange(0, 600)
        self.iv_max.setValue(5)
        row.addWidget(self.iv_max)
        row.addWidget(QLabel("秒"))
        self.shuffle_check = QCheckBox("随机打乱")
        self.shuffle_check.setChecked(True)
        row.addWidget(self.shuffle_check)
        self.force_check = QCheckBox("强投")
        row.addWidget(self.force_check)
        row.addWidget(QLabel("Gas"))
        self.gas_spin = QSpinBox()
        self.gas_spin.setRange(0, 30000000)
        self.gas_spin.setSingleStep(100000)
        self.gas_spin.setValue(0)
        self.gas_spin.setSpecialValueText("自动")
        self.gas_spin.setFixedWidth(105)
        row.addWidget(self.gas_spin)
        row.addWidget(QLabel("最小分配"))
        self.min_alloc_spin = QDoubleSpinBox()
        self.min_alloc_spin.setRange(0, 1000000)
        self.min_alloc_spin.setDecimals(2)
        self.min_alloc_spin.setValue(10)
        self.min_alloc_spin.setSuffix(" AERO")
        self.min_alloc_spin.setFixedWidth(95)
        self.min_alloc_spin.setToolTip("分配时：仓位可分配额小于此值的跳过（这类小仓位多为没锁满 4 年、接近解锁期限的）；填 0 = 不启用此过滤")
        row.addWidget(self.min_alloc_spin)
        layout.addLayout(row)

        # 第二行按钮：组 LP / LP 奖励（与第一行共用间隔/随机打乱/Gas）
        row2 = QHBoxLayout()
        self.btn_lp_dry = QPushButton("组LP・试运行")
        self.btn_lp_dry.clicked.connect(lambda: self.start_task("lp", False))
        row2.addWidget(self.btn_lp_dry)
        self.btn_lp_exec = QPushButton("组LP・执行")
        self.btn_lp_exec.clicked.connect(lambda: self.start_task("lp", True))
        row2.addWidget(self.btn_lp_exec)
        self.btn_lpc_dry = QPushButton("LP奖励・试运行")
        self.btn_lpc_dry.clicked.connect(lambda: self.start_task("lpclaim", False))
        row2.addWidget(self.btn_lpc_dry)
        self.btn_lpc_exec = QPushButton("LP奖励・执行")
        self.btn_lpc_exec.clicked.connect(lambda: self.start_task("lpclaim", True))
        row2.addWidget(self.btn_lpc_exec)
        row2.addWidget(QLabel("最小入池 $"))
        self.min_deploy = QDoubleSpinBox()
        self.min_deploy.setRange(0, 100000)
        self.min_deploy.setDecimals(2)
        self.min_deploy.setValue(2.0)
        self.min_deploy.setFixedWidth(85)
        self.min_deploy.setToolTip("组 LP：按低边实际能入池的金额低于此值时跳过（避免尘埃仓位）")
        row2.addWidget(self.min_deploy)
        row2.addWidget(QLabel("滑点 bps"))
        self.slip_spin = QSpinBox()
        self.slip_spin.setRange(0, 2000)
        self.slip_spin.setValue(50)
        self.slip_spin.setFixedWidth(70)
        row2.addWidget(self.slip_spin)
        row2.addStretch(1)
        layout.addLayout(row2)

        # 日志框（占满剩余空间）
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Menlo", 11))
        layout.addWidget(self.log_box, 1)
        # 日志框建好后再接自动解析，确保粘贴触发时能立即显示结果。
        self.inputdata_edit.textChanged.connect(self.auto_parse_inputdata)

        self.action_buttons = [self.btn_alloc_dry, self.btn_alloc_exec,
                               self.btn_claim_dry, self.btn_claim_exec,
                               self.btn_lp_dry, self.btn_lp_exec,
                               self.btn_lpc_dry, self.btn_lpc_exec]

        self.log("界面 v12 已加载（领取全集扫描 + 批量读提速：当前池 + 全部历史池一次领完；带自定义 Gas：显示「自动」= 自动估算）")
        self.log(f"默认目标池: {DEFAULT_POOL}（WETH/cbBTC 池；粘贴 inputdata 后自动解析并替换，清空恢复默认）")
        self.log(f"组 LP / LP 奖励：AERO/USDC 全范围池 {LP_POOL}，质押 gauge {LP_GAUGE}（第二行按钮，与第一行共用间隔/打乱/Gas）")
        path = find_vote_txt()
        if path:
            try:
                n = len(load_keys(path))
                self.log(f"已找到私钥文件 {path}：{n} 个地址（每次运行前会重新读取）")
            except Exception as e:
                self.log(f"vote.txt 读取失败: {str(e)[:120]}")
        else:
            self.log("⚠ 未找到 vote.txt：请把 vote.txt 放在脚本同目录，然后重新打开本程序")

    def log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"[{ts}] {msg}")

    def auto_parse_inputdata(self):
        """inputdata 变化时自动解析；有效内容立即替换目标池。

        与原版 vote_qt 相同，编辑过程中的半截/无效内容不刷失败日志；错误先记下，
        真正启动分配时由 sync_target_pool_from_inputdata() 严格拦截，避免误用旧池。
        """
        raw = self.inputdata_edit.toPlainText().strip()
        key = "".join(raw.split()).lower()
        if key == self._last_inputdata_key:
            return
        self._last_inputdata_key = key

        if not key:
            changed = self.target_pool != DEFAULT_POOL or self._inputdata_error is not None
            self.target_pool = DEFAULT_POOL
            self._inputdata_error = None
            if changed:
                self.log(f"inputdata 已清空，目标池恢复默认: {DEFAULT_POOL}")
            return

        try:
            tid, pools = parse_allocate_inputdata(raw)
        except ValueError as e:
            self._inputdata_error = str(e)
            return

        self._inputdata_error = None
        self.target_pool = pools[0][0]
        detail = "；".join(f"{addr}（{amt/1e18:.4f}）" for addr, amt in pools)
        if len(pools) == 1:
            self.log(f"✓ 已自动解析（样本 tokenId {tid}）：目标池 = {detail} —— 已替换分配目标池")
        else:
            self.log(f"✓ 已自动解析（样本 tokenId {tid}，共 {len(pools)} 个池）：{detail} "
                     f"—— 沿用第一个池 {self.target_pool} 作为分配目标池")

    def sync_target_pool_from_inputdata(self):
        """启动分配前复核输入框；非空但无效时抛错，绝不静默沿用默认池或上一个池。"""
        self.auto_parse_inputdata()
        if self._inputdata_error:
            raise ValueError(self._inputdata_error)

    def start_task(self, mode, execute):
        if mode == "allocate":
            try:
                self.sync_target_pool_from_inputdata()
            except ValueError as e:
                self.log(f"inputdata 解析失败，未启动分配：{e}")
                QMessageBox.warning(self, "inputdata 解析失败", str(e))
                return
        path = find_vote_txt()
        if not path:
            QMessageBox.warning(self, "未找到 vote.txt", "请把 vote.txt 放在脚本同目录")
            return
        try:
            keys = load_keys(path)
        except Exception as e:
            QMessageBox.warning(self, "vote.txt 读取失败", str(e)[:200])
            return
        if not keys:
            QMessageBox.warning(self, "vote.txt 为空", "vote.txt 里没有可用的私钥行")
            return
        if self.shuffle_check.isChecked():
            keys = list(keys)
            random.shuffle(keys)
        iv_min = min(self.iv_min.value(), self.iv_max.value())
        iv_max = max(self.iv_min.value(), self.iv_max.value())
        action_names = {"allocate": "分配", "claim": "领取",
                        "lp": "组LP", "lpclaim": "LP奖励领取"}
        if execute:
            extra = ""
            if mode == "allocate":
                extra = f"\n目标池: {self.target_pool}"
            elif mode == "lp":
                extra = f"\n池: AERO/USDC 全范围池 {LP_POOL}（按低边组，自动全额质押）"
            elif mode == "lpclaim":
                extra = f"\n领取对象: gauge {LP_GAUGE} 的排放奖励（AERO）"
            if QMessageBox.question(
                    self, "确认执行",
                    f"将对 {len(keys)} 个地址执行【{action_names[mode]}】并发送真实交易{extra}，继续？") != QMessageBox.StandardButton.Yes:
                return
        gas_val = self.gas_spin.value()
        self.worker = Worker(mode, execute, keys, self.target_pool,
                             self.force_check.isChecked(), iv_min, iv_max, gas_val,
                             self.min_deploy.value(), self.slip_spin.value(),
                             min_alloc=self.min_alloc_spin.value())
        self.worker.log.connect(self.log)
        self.worker.finished_all.connect(self.task_done)
        for b in self.action_buttons:
            b.setEnabled(False)
        self.btn_stop.setEnabled(True)
        detail = ""
        if mode == "allocate":
            detail = f"，目标池 {self.target_pool}"
            if self.min_alloc_spin.value() > 0:
                detail += f"，可分配额 < {self.min_alloc_spin.value():g} AERO 的仓位跳过"
        elif mode == "claim":
            detail = "；池与奖励合约按各仓位链上分配自动识别"
        elif mode == "lp":
            detail = f"；池 {LP_POOL}，按低边组 + 自动质押，最小入池 ${self.min_deploy.value():.2f}，滑点 {self.slip_spin.value()} bps"
        elif mode == "lpclaim":
            detail = f"；领取 gauge {LP_GAUGE} 的排放（AERO）"
        self.log(f"开始{action_names[mode]}（{'执行' if execute else '试运行'}）：{len(keys)} 个地址"
                 + ("，顺序已随机打乱" if self.shuffle_check.isChecked() else "")
                 + detail
                 + (f"，地址间隔 {iv_min}~{iv_max} 秒随机" if iv_max > 0 else "")
                 + (f"，Gas 手动 {gas_val:,}" if gas_val > 0 else "，Gas 自动估算"))
        self.worker.start()

    def stop_task(self):
        if self.worker:
            self.worker.stop()
            self.log("正在停止（当前地址处理完即停）…")
            self.btn_stop.setEnabled(False)

    def task_done(self):
        for b in self.action_buttons:
            b.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.worker = None


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
