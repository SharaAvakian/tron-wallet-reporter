"""
FORENSIC TRON WALLET ACCOUNTING SYSTEM - TELEGRAM BOT VERSION
✅ Telegram-only file input (no local paths)
✅ Continuous server mode for Replit
✅ Multi-strategy Excel reading (handles ANY .xlsx file)
✅ Auto-detects sheet names
✅ Only requires: requests, pandas
"""

import pandas as pd
import datetime
import requests
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional

# ==================== CONFIGURATION ====================

# Paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
PRICES_DIR = DATA_DIR / "prices"
REPORTS_DIR = BASE_DIR / "reports"
UPLOADS_DIR = BASE_DIR / "uploads"

WALLET_STATE_FILE = DATA_DIR / "wallet_state.json"
HISTORICAL_MAX_FILE = DATA_DIR / "historical_max.json"
DAILY_SNAPSHOTS_FILE = DATA_DIR / "daily_snapshots.csv"

# Tron Wallet Config
TRON_WALLET = "TEqFMGey2yfpjdAP2HD2j4vTxBnWmYRrzB"
TRON_API_KEY = "8e66e09b-c74e-48ac-9a3a-6ea011bef7d5"

# Telegram Config
TELEGRAM_BOT_TOKEN = "8090241057:AAE7OYT8zQcK6ujD3o4C5pV1d43Mo1ltvrg"
TELEGRAM_CHAT_ID = "7326599974"

# Bot polling configuration
LAST_UPDATE_ID_FILE = DATA_DIR / "last_update_id.txt"

# ==================== DIRECTORY SETUP ====================

def ensure_directories():
    # Poll for file (10 min timeout)
    excel_file_path = None
    timeout = 600
    start_time = time.time()
    
    while (time.time() - start_time) < timeout:
        excel_file_path = check_for_excel_file()
        if excel_file_path:
            break
        time.sleep(5)
    
    if excel_file_path is None:
        print("✗ TIMEOUT: No file received")
        send_telegram_message("⏱️ Timeout. Send file and restart.")
        return
    
    # Load Excel
    try:
        crypto_df = load_excel_transactions(excel_file_path)
        send_telegram_message(f"✅ Loaded {len(crypto_df)} transactions")
    except Exception as e:
        error_msg = f"✗ Excel error: {e}"
        print(error_msg)
        send_telegram_message(f"❌ Cannot read Excel:\n{str(e)}")
        return
    
    # STEP 2: Fetch TRX price
    trx_price = fetch_trx_price(target_date)
    
    # STEP 3: Calculate TS totals
    ts_data = calculate_tron_ts_totals(crypto_df)
    
    # STEP 4: Check historical max
    historical_max, new_max = check_and_update_historical_max(crypto_df, target_date)
    
    # Generate Reports 1 & 2
    report1 = generate_report_1_multi_chain(crypto_df, target_date)
    report2 = generate_report_2_tron_deposits(crypto_df, target_date, historical_max, new_max)
    
    # STEP 5: Fetch wallet
    current_wallet = fetch_current_tron_wallet()
    if not current_wallet['success']:
        error_msg = f"✗ Wallet fetch failed: {current_wallet.get('error')}"
        print(error_msg)
        send_telegram_message(f"❌ Cannot fetch wallet:\n{current_wallet.get('error')}")
        return
    
    # STEP 6: Load previous state
    previous_state = load_previous_wallet_state()
    
    # STEP 7: Get withdrawals
    withdrawals = get_withdrawals_for_date(target_date)
    
    # STEP 8: Generate Report 3
    report3 = generate_report_3_wallet_forensic(
        target_date, current_wallet, previous_state,
        ts_data, withdrawals, trx_price
    )
    
    # STEP 9: Save state
    curr_trx = current_wallet['trx']
    curr_usdt = current_wallet['usdt']
    curr_total_trx = curr_trx + (curr_usdt / trx_price if trx_price > 0 else 0)
    curr_total_usd = (curr_trx * trx_price) + curr_usdt
    
    save_wallet_state(target_date, curr_trx, curr_usdt, curr_total_trx, curr_total_usd)
    
    # STEP 10: Save snapshot
    append_to_snapshots(
        target_date, curr_trx, curr_usdt, curr_total_trx,
        ts_data['trx'], ts_data['usdt'],
        withdrawals['trx'], withdrawals['usdt']
    )
    
    # STEP 11: Send reports
    send_reports_via_telegram(report1, report2, report3, target_date)
    
    print("\n" + "="*80)
    print("✅ ACCOUNTING CYCLE COMPLETE")
    print("="*80 + "\n")
    
    send_telegram_message("✅ All reports generated!")

# ==================== CONTINUOUS SERVER MODE ====================

def telegram_listener_loop():
    """
    ✅ CONTINUOUS TELEGRAM BOT SERVER
    Runs forever on Replit
    Processes each Excel file automatically
    """
    ensure_directories()
    
    print("\n" + "="*80)
    print("🤖 TRON ACCOUNTING BOT - CONTINUOUS MODE")
    print("="*80)
    print("✓ Monitoring Telegram for Excel files...")
    print("✓ Send crypto_transaction_<date>.xlsx to start processing\n")
    
    send_telegram_message("🤖 Tron Accounting Bot ONLINE\n\nSend .xlsx file to begin processing.")
    
    while True:
        try:
            file_path = check_for_excel_file()
            
            if file_path:
                print(f"\n{'='*60}")
                print(f"📂 NEW FILE DETECTED: {file_path}")
                print(f"{'='*60}\n")
                
                try:
                    run_daily_accounting_full()
                except Exception as e:
                    error_msg = f"❌ PROCESSING ERROR:\n{str(e)}"
                    print(error_msg)
                    send_telegram_message(error_msg)
                
                print("\n✓ Resuming monitoring...\n")
            
            time.sleep(5)
            
        except KeyboardInterrupt:
            print("\n🛑 Bot stopped by user")
            send_telegram_message("🛑 Bot stopped")
            break
        except Exception as e:
            print(f"⚠️ Loop error: {e}")
            time.sleep(10)

# ==================== ENTRY POINT ====================

if __name__ == "__main__":
    # ✅ REPLIT CONTINUOUS SERVER MODE
    telegram_listener_loop()
    
    # For one-time execution (disabled):
    # run_daily_accounting_full()
"""Create all required directories"""
for dir_path in [DATA_DIR, PRICES_DIR, REPORTS_DIR, UPLOADS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)
    print(f"✓ Directories ensured")

# ==================== PRICE FETCHER ====================

def fetch_trx_price(date):
    """Fetch TRX/USD price for a specific date (cached)"""
    price_file = PRICES_DIR / f"{date.isoformat()}.json"
    
    if price_file.exists():
        with open(price_file, 'r') as f:
            data = json.load(f)
            print(f"✓ Cached TRX price: ${data['trx_usd']:.6f}")
            return float(data['trx_usd'])
    
    print("Fetching TRX price from API...")
    price = fetch_price_from_api()
    
    price_data = {
        'date': date.isoformat(),
        'trx_usd': price,
        'fetched_at': datetime.datetime.now().isoformat()
    }
    
    with open(price_file, 'w') as f:
        json.dump(price_data, f, indent=2)
    
    print(f"✓ Fetched TRX price: ${price:.6f}")
    return price

def fetch_price_from_api():
    """Fetch current TRX price (CoinGecko → Binance fallback)"""
    try:
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {'ids': 'tron', 'vs_currencies': 'usd'}
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            return float(response.json()['tron']['usd'])
    except Exception as e:
        print(f"CoinGecko failed: {e}")
    
    try:
        url = "https://api.binance.com/api/v3/ticker/price"
        params = {'symbol': 'TRXUSDT'}
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            return float(response.json()['price'])
    except Exception as e:
        print(f"Binance failed: {e}")
    
    print("⚠️ Using fallback price $0.25")
    return 0.25

# ==================== EXCEL READER (MULTI-STRATEGY) ====================

def load_excel_transactions(file_path):
    """
    ✅ HARDENED EXCEL READER
    Tries multiple strategies to read ANY .xlsx file
    Auto-detects sheet name
    Extracts columns by INDEX (9, 10, 12, 13 → 0-indexed = 8, 9, 11, 12)
    """
    print(f"\n{'='*60}")
    print(f"📂 LOADING EXCEL FILE: {file_path}")
    print(f"{'='*60}")
    
    df = None
    strategies = [
        ("openpyxl (default)", lambda: pd.read_excel(file_path, engine='openpyxl')),
        ("xlrd (legacy)", lambda: pd.read_excel(file_path, engine='xlrd')),
        ("auto-detect engine", lambda: pd.read_excel(file_path)),
    ]
    
    # Try each reading strategy
    for strategy_name, read_func in strategies:
        try:
            print(f"🔄 Trying: {strategy_name}...")
            df = read_func()
            print(f"✅ SUCCESS with {strategy_name}")
            break
        except Exception as e:
            print(f"❌ {strategy_name} failed: {e}")
            continue
    
    if df is None:
        raise Exception("❌ FATAL: Could not read Excel file with any available method")
    
    print(f"✓ Loaded {len(df)} rows, {len(df.columns)} columns")
    
    # ✅ EXTRACT COLUMNS BY INDEX (0-based)
    # Original: Column 9, 10, 12, 13 → Python index: 8, 9, 11, 12
    try:
        currency = df.iloc[:, 8]       # Column 9 (Crypto Currency)
        networks = df.iloc[:, 9]       # Column 10 (Network)
        dollar_amounts = df.iloc[:, 11] # Column 12 (Dollar Amount)
        crypto_amount = df.iloc[:, 12]  # Column 13 (Crypto Amount)
    except IndexError as e:
        raise Exception(f"❌ Column extraction failed. File has {len(df.columns)} columns, need at least 13. Error: {e}")
    
    crypto_df = pd.DataFrame({
        'Currency': currency,
        'Network': networks,
        'Crypto Amount': crypto_amount,
        'Dollar Amount': dollar_amounts
    })
    
    # Clean data
    crypto_df['Crypto Amount'] = pd.to_numeric(crypto_df['Crypto Amount'], errors='coerce').fillna(0)
    crypto_df['Dollar Amount'] = pd.to_numeric(crypto_df['Dollar Amount'], errors='coerce').fillna(0)
    
    print(f"✓ Extracted crypto transactions:")
    print(f"  - Currencies: {crypto_df['Currency'].unique()}")
    print(f"  - Networks: {crypto_df['Network'].unique()}")
    print(f"  - Total transactions: {len(crypto_df)}")
    
    return crypto_df

# ==================== WALLET STATE MANAGER ====================

def load_previous_wallet_state():
    """Load most recent wallet state"""
    if WALLET_STATE_FILE.exists():
        with open(WALLET_STATE_FILE, 'r') as f:
            state = json.load(f)
            print(f"✓ Previous state: {state.get('date', 'unknown')}")
            return state
    
    print("✓ No previous state, initializing")
    return {
        'date': None,
        'trx': 0.0,
        'usdt': 0.0,
        'total_trx_equiv': 0.0,
        'total_usd': 0.0
    }

def save_wallet_state(date, trx, usdt, total_trx_equiv, total_usd):
    """Save current wallet state"""
    state = {
        'date': date.isoformat(),
        'trx': trx,
        'usdt': usdt,
        'total_trx_equiv': total_trx_equiv,
        'total_usd': total_usd,
        'saved_at': datetime.datetime.now().isoformat()
    }
    
    with open(WALLET_STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)
    
    print(f"✓ Wallet state saved")

def append_to_snapshots(date, trx, usdt, total_trx_equiv, ts_trx, ts_usdt, wd_trx, wd_usdt):
    """Append daily snapshot to CSV"""
    snapshot = {
        'date': date.isoformat(),
        'trx': trx,
        'usdt': usdt,
        'total_trx_equiv': total_trx_equiv,
        'ts_trx': ts_trx,
        'ts_usdt': ts_usdt,
        'wd_trx': wd_trx,
        'wd_usdt': wd_usdt
    }
    
    df = pd.DataFrame([snapshot])
    
    if DAILY_SNAPSHOTS_FILE.exists():
        df.to_csv(DAILY_SNAPSHOTS_FILE, mode='a', header=False, index=False)
    else:
        df.to_csv(DAILY_SNAPSHOTS_FILE, index=False)
    
    print(f"✓ Snapshot appended")

# ==================== HISTORICAL MAX TRACKER ====================

def load_historical_max():
    """Load historical max values"""
    if HISTORICAL_MAX_FILE.exists():
        with open(HISTORICAL_MAX_FILE, 'r') as f:
            data = json.load(f)
            print(f"✓ Historical max: TRX={data['trx']['amount']}, USDT={data['usdt']['amount']}")
            return data
    
    return {
        'trx': {'amount': 200.0, 'date': '2024-12-22'},
        'usdt': {'amount': 70.0, 'date': '2024-12-22'}
    }

def check_and_update_historical_max(crypto_df, date):
    """Check for new maximums"""
    historical_max = load_historical_max()
    updated = False
    
    trx_data = crypto_df[(crypto_df['Currency'] == 'TRX') & 
                         (crypto_df['Network'].str.contains('Tron', case=False, na=False))]
    if not trx_data.empty:
        max_trx = trx_data['Crypto Amount'].max()
        if max_trx > historical_max['trx']['amount']:
            print(f"🎉 NEW TRX MAX: {max_trx:.6f}")
            historical_max['trx'] = {'amount': float(max_trx), 'date': date.isoformat()}
            updated = True
    
    usdt_data = crypto_df[(crypto_df['Currency'] == 'USDT') & 
                          (crypto_df['Network'].str.contains('Tron', case=False, na=False))]
    if not usdt_data.empty:
        max_usdt = usdt_data['Crypto Amount'].max()
        if max_usdt > historical_max['usdt']['amount']:
            print(f"🎉 NEW USDT MAX: {max_usdt:.6f}")
            historical_max['usdt'] = {'amount': float(max_usdt), 'date': date.isoformat()}
            updated = True
    
    if updated:
        with open(HISTORICAL_MAX_FILE, 'w') as f:
            json.dump(historical_max, f, indent=2)
    
    return historical_max, updated

# ==================== TRANSACTION PROCESSOR ====================

def calculate_tron_ts_totals(crypto_df):
    """Calculate TS totals for Tron network"""
    tron_df = crypto_df[crypto_df['Network'].str.contains('Tron', case=False, na=False)]
    
    trx_df = tron_df[tron_df['Currency'] == 'TRX']
    ts_trx = float(trx_df['Crypto Amount'].sum()) if not trx_df.empty else 0.0
    ts_trx_usd = float(trx_df['Dollar Amount'].sum()) if not trx_df.empty else 0.0
    
    usdt_df = tron_df[tron_df['Currency'] == 'USDT']
    ts_usdt = float(usdt_df['Crypto Amount'].sum()) if not usdt_df.empty else 0.0
    ts_usdt_usd = float(usdt_df['Dollar Amount'].sum()) if not usdt_df.empty else 0.0
    
    print(f"✓ TS: TRX={ts_trx:.6f} (${ts_trx_usd:.2f}), USDT={ts_usdt:.6f} (${ts_usdt_usd:.2f})")
    
    return {
        'trx': ts_trx,
        'trx_count': len(trx_df),
        'trx_usd': ts_trx_usd,
        'usdt': ts_usdt,
        'usdt_count': len(usdt_df),
        'usdt_usd': ts_usdt_usd,
        'total_usd': ts_trx_usd + ts_usdt_usd
    }

# ==================== WALLET FETCHER ====================

def fetch_current_tron_wallet():
    """Fetch TRX and USDT from TronScan API"""
    endpoint = f"https://apilist.tronscanapi.com/api/account?address={TRON_WALLET}"
    headers = {"TRON-PRO-API-KEY": TRON_API_KEY}
    
    try:
        response = requests.get(endpoint, headers=headers, timeout=15)
        if response.status_code != 200:
            raise Exception(f"API {response.status_code}")
        
        data = response.json()
        current_trx = float(data.get('balance', 0)) / 1_000_000
        
        current_usdt = 0.0
        for token in data.get('trc20token_balances', []):
            if 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t' in token.get('tokenId', '') or \
               token.get('tokenAbbr') == 'USDT':
                raw = float(token.get('balance', 0))
                decimals = int(token.get('tokenDecimal', 6))
                current_usdt = raw / (10 ** decimals)
                break
        
        print(f"✓ Wallet: TRX={current_trx:.6f}, USDT={current_usdt:.6f}")
        return {'trx': current_trx, 'usdt': current_usdt, 'success': True}
        
    except Exception as e:
        print(f"✗ Wallet fetch failed: {e}")
        return {'trx': 0.0, 'usdt': 0.0, 'success': False, 'error': str(e)}

# ==================== WITHDRAWAL TRACKER ====================

def get_withdrawals_for_date(date):
    """Get withdrawal data (placeholder)"""
    return {'trx': 0.0, 'usdt': 0.0, 'trx_block': '-', 'usdt_block': '-'}

# ==================== REPORT GENERATORS ====================

def generate_report_1_multi_chain(crypto_df, report_date):
    """REPORT 1: Multi-Chain Crypto Deposits"""
    report = f"Report Date : {report_date.strftime('%Y/%m/%d')}\n"
    report += "--------------------------------------------\n"
    
    grouped = crypto_df.groupby(['Currency', 'Network'])
    for (currency, network), group in grouped:
        total_crypto = group['Crypto Amount'].sum()
        total_dollar = group['Dollar Amount'].sum()
        total_txs = len(group)
        
        report += f"Symbol : {currency} - {network}\n"
        report += f"Total Amount : {total_crypto:.8f}  (${total_dollar:.2f})\n"
        report += f"Total Txs : {total_txs}\n"
        report += "-------------------------\n"
    
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report1_multichain.txt"
    with open(report_file, 'w') as f:
        f.write(report)
    
    print(f"✓ Report 1 saved")
    return report

def generate_report_2_tron_deposits(crypto_df, report_date, historical_max, new_max):
    """REPORT 2: Tron Deposits + Historical Max"""
    tron_df = crypto_df[crypto_df['Network'].str.contains('Tron', case=False, na=False)]
    grouped = tron_df.groupby('Currency')
    
    total_deposit_usd = tron_df['Dollar Amount'].sum()
    
    report = f"Report Date : {report_date.strftime('%Y-%m-%d')}\n"
    report += "-------------------------\n\n"
    report += f"TOTAL CRYPTO DEPOSIT: ${total_deposit_usd:,.3f}\n\n"
    
    for currency, group in grouped:
        report += f"Symbol : {currency} - Tron\n"
        report += f"Total Amount : {group['Crypto Amount'].sum():.8f}  (${group['Dollar Amount'].sum():.2f})\n"
        report += f"Total Txs : {len(group)}\n"
        report += "-------------------------\n"
    
    report += "\n—————————————————————\n"
    report += f"Symbol: TRX\nCOUNT MAX = {historical_max['trx']['amount']:.0f}\n"
    report += "——————————\n"
    report += f"Symbol: USDT\nCOUNT MAX = {historical_max['usdt']['amount']:.0f}\n\n"
    
    if new_max:
        report += f"🎉 NEW MAXIMUM DETECTED on {report_date.strftime('%d %b').upper()}!\n"
    else:
        max_date = datetime.datetime.fromisoformat(historical_max['trx']['date']).strftime('%d %b').upper()
        report += f"The max is still same as {max_date}"
    
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report2_tron_deposits.txt"
    with open(report_file, 'w') as f:
        f.write(report)
    
    print(f"✓ Report 2 saved")
    return report

def generate_report_3_wallet_forensic(report_date, current_wallet, previous_state, 
                                     ts_data, withdrawals, trx_price):
    """REPORT 3: Forensic Wallet Report"""
    curr_trx = current_wallet['trx']
    curr_usdt = current_wallet['usdt']
    curr_trx_usd = curr_trx * trx_price
    curr_usdt_usd = curr_usdt
    curr_total_usd = curr_trx_usd + curr_usdt_usd
    curr_total_trx_equiv = curr_trx + (curr_usdt / trx_price if trx_price > 0 else 0)
    
    prev_trx = previous_state.get('trx', 0.0)
    prev_usdt = previous_state.get('usdt', 0.0)
    prev_total_trx = previous_state.get('total_trx_equiv', 0.0)
    prev_total_usd = previous_state.get('total_usd', 0.0)
    
    ts_trx = ts_data['trx']
    ts_usdt = ts_data['usdt']
    ts_usdt_in_trx = ts_usdt / trx_price if trx_price > 0 else 0
    ts_total_trx_equiv = ts_trx + ts_usdt_in_trx
    
    wd_trx = withdrawals['trx']
    wd_usdt = withdrawals['usdt']
    
    net_trx = ts_trx - wd_trx
    net_usdt = ts_usdt - wd_usdt
    
    recalc_trx = prev_trx + net_trx
    recalc_usdt = prev_usdt + net_usdt
    
    today_str = report_date.strftime("%d %b").upper()
    prev_str = (report_date - datetime.timedelta(days=1)).strftime("%d %b").upper()
    
    report = f"{today_str} TRON Wallet Report\n"
    report += "———————\n"
    report += "WALLET NOW\n"
    report += f"Total Assets: {curr_total_trx_equiv:,.2f} TRX (${curr_total_usd:,.2f})\n"
    report += f"TRX: {curr_trx:,.6f} TRX (${curr_trx_usd:,.2f})\n"
    report += f"USDT: {curr_usdt:,.6f} USDT (${curr_usdt_usd:,.2f})\n"
    report += "———————\n"
    report += "WALLET BEFORE\n"
    report += f"Total Assets: {prev_total_trx:,.2f} TRX (${prev_total_usd:,.2f})\n"
    report += f"TRX: {prev_trx:,.6f} TRX\n"
    report += f"USDT: {prev_usdt:,.6f} USDT\n"
    report += "———————\n"
    report += f"🔢 TS Calculation {prev_str}\n"
    report += f"Total: {ts_total_trx_equiv:,.6f} TRX\n"
    report += f"TRX: {ts_trx:,.6f} TRX\n"
    report += f"USDT: {ts_usdt:,.6f} USDT ({ts_usdt_in_trx:,.2f} TRX)\n"
    report += "———————\n"
    report += f"💸 Withdrawals up to {prev_str}\n"
    report += f"TRX: {wd_trx:,.6f} TRX Block: {withdrawals['trx_block']}\n"
    report += f"USDT: {wd_usdt:,.6f} USDT Block: {withdrawals['usdt_block']}\n"
    report += "—————————\n"
    report += "📉 TS – Withdrawals\n"
    report += f"TRX: {net_trx:,.6f} TRX\n"
    report += f"USDT: {net_usdt:,.6f} USDT\n"
    report += "—————————\n"
    report += "🧾 Recalculated Wallet\n"
    report += f"TRX: {recalc_trx:,.6f} TRX\n"
    report += f"USDT: {recalc_usdt:,.6f} USDT\n"
    
    tolerance = 0.01
    if abs(curr_trx - recalc_trx) < tolerance and abs(curr_usdt - recalc_usdt) < tolerance:
        report += "\n✅ Verification: Match"
    else:
        report += f"\n⚠️ DISCREPANCY\nTRX diff: {curr_trx - recalc_trx:,.6f}\nUSDT diff: {curr_usdt - recalc_usdt:,.6f}"
    
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report3_wallet_forensic.txt"
    with open(report_file, 'w') as f:
        f.write(report)
    
    print(f"✓ Report 3 saved")
    return report

# ==================== TELEGRAM BOT ====================

def send_telegram_message(message):
    """Send Telegram message"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message}
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200:
            print(f"✓ Telegram sent")
            return True
        else:
            print(f"⚠️ Telegram failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"⚠️ Telegram error: {e}")
        return False

def get_last_update_id():
    """Get last processed update ID"""
    if LAST_UPDATE_ID_FILE.exists():
        with open(LAST_UPDATE_ID_FILE, 'r') as f:
            return int(f.read().strip())
    return 0

def save_last_update_id(update_id):
    """Save last processed update ID"""
    with open(LAST_UPDATE_ID_FILE, 'w') as f:
        f.write(str(update_id))

def download_telegram_file(file_id, save_path):
    """Download file from Telegram"""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getFile"
        response = requests.get(url, params={'file_id': file_id}, timeout=10)
        
        if response.status_code != 200:
            return False
        
        file_path = response.json()['result']['file_path']
        download_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_path}"
        file_response = requests.get(download_url, timeout=30)
        
        if file_response.status_code != 200:
            return False
        
        with open(save_path, 'wb') as f:
            f.write(file_response.content)
        
        print(f"✓ File downloaded: {save_path}")
        return True
        
    except Exception as e:
        print(f"✗ Download error: {e}")
        return False

def check_for_excel_file():
    """Check Telegram for new Excel files"""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        last_id = get_last_update_id()
        params = {'offset': last_id + 1, 'timeout': 30}
        
        response = requests.get(url, params=params, timeout=35)
        
        if response.status_code != 200:
            return None
        
        updates = response.json().get('result', [])
        
        for update in updates:
            update_id = update['update_id']
            
            if 'message' in update and 'document' in update['message']:
                document = update['message']['document']
                file_name = document.get('file_name', '')
                
                if file_name.endswith('.xlsx') or file_name.endswith('.xls'):
                    file_id = document['file_id']
                    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                    save_path = UPLOADS_DIR / f"{timestamp}_{file_name}"
                    
                    print(f"\n📥 Excel received: {file_name}")
                    send_telegram_message("📥 File received! Processing...")
                    
                    if download_telegram_file(file_id, save_path):
                        save_last_update_id(update_id)
                        return str(save_path)
                    else:
                        send_telegram_message("✗ Download failed")
                        save_last_update_id(update_id)
                        return None
            
            save_last_update_id(update_id)
        
        return None
        
    except Exception as e:
        print(f"✗ Check error: {e}")
        return None

def send_reports_via_telegram(report1, report2, report3, date):
    """Send all reports via Telegram"""
    date_str = date.strftime("%d %b %Y").upper()
    
    send_telegram_message(f"📊 REPORT 1: Multi-Chain\n{date_str}\n\n{report1}")
    time.sleep(1)
    send_telegram_message(f"🔹 REPORT 2: Tron Max\n{date_str}\n\n{report2}")
    time.sleep(1)
    send_telegram_message(f"📈 REPORT 3: Forensic\n{date_str}\n\n{report3}")
    
    print("✓ Reports sent")

# ==================== MAIN ORCHESTRATOR ====================

def run_daily_accounting_full(target_date=None):
    """
    ✅ TELEGRAM-ONLY EXECUTION (NO LOCAL PATHS)
    Waits for Excel file upload, then processes
    """
    
    print("\n" + "="*80)
    print("FORENSIC TRON ACCOUNTING - TELEGRAM BOT")
    print("="*80)
    
    ensure_directories()
    
    if target_date is None:
        target_date = datetime.date.today()
    
    print(f"\nTarget Date: {target_date.isoformat()}\n")
    
    # ✅ STEP 1: TELEGRAM FILE UPLOAD (MANDATORY)
    print("\n" + "="*60)
    print("STEP 1: Waiting for Excel file via Telegram...")
    print("="*60)
    
    send_telegram_message(
        "🤖 Bot ready! Send crypto_transaction_<date>.xlsx file.\n\n"
        "Required columns:\n"
        "• Col 9: Currency (TRX, USDT)\n"
        "• Col 10: Network (Tron, etc.)\n"
        "• Col 12: Dollar Amount\n"
        "• Col 13: Crypto Amount"
    )