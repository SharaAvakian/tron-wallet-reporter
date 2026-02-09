"""
FORENSIC TRON WALLET ACCOUNTING SYSTEM - TELEGRAM FILE UPLOAD VERSION
Generates 3 daily reports + Telegram notifications
Accepts Excel file uploads via Telegram bot
All in one file - preserves original logic structure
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

# Telegram Config (PLACEHOLDERS)
TELEGRAM_BOT_TOKEN = "8090241057:AAE7OYT8zQcK6ujD3o4C5pV1d43Mo1ltvrg"
TELEGRAM_CHAT_ID = "@AggregateTronWalletbot"

# Bot polling configuration
LAST_UPDATE_ID_FILE = DATA_DIR / "last_update_id.txt"

# ==================== DIRECTORY SETUP ====================

def ensure_directories():
    """Create all required directories"""
    for dir_path in [DATA_DIR, PRICES_DIR, REPORTS_DIR, UPLOADS_DIR]:
        dir_path.mkdir(parents=True, exist_ok=True)
    print(f"✓ Directories ensured: {DATA_DIR}, {PRICES_DIR}, {REPORTS_DIR}, {UPLOADS_DIR}")

# ==================== PRICE FETCHER ====================

def fetch_trx_price(date):
    """
    Fetch TRX/USD price for a specific date
    Uses cached price if available, otherwise fetches from API
    """
    price_file = PRICES_DIR / f"{date.isoformat()}.json"
    
    # Check cache first
    if price_file.exists():
        with open(price_file, 'r') as f:
            data = json.load(f)
            print(f"✓ Using cached TRX price: ${data['trx_usd']:.6f}")
            return float(data['trx_usd'])
    
    # Fetch from API
    print("Fetching TRX price from API...")
    price = fetch_price_from_api()
    
    # Cache the price
    price_data = {
        'date': date.isoformat(),
        'trx_usd': price,
        'fetched_at': datetime.datetime.now().isoformat()
    }
    
    with open(price_file, 'w') as f:
        json.dump(price_data, f, indent=2)
    
    print(f"✓ Fetched and cached TRX price: ${price:.6f}")
    return price

def fetch_price_from_api():
    """Fetch current TRX price from CoinGecko (fallback to Binance)"""
    # Try CoinGecko first
    try:
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {'ids': 'tron', 'vs_currencies': 'usd'}
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            return float(data['tron']['usd'])
    except Exception as e:
        print(f"CoinGecko failed: {e}")
    
    # Fallback to Binance
    try:
        url = "https://api.binance.com/api/v3/ticker/price"
        params = {'symbol': 'TRXUSDT'}
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            return float(data['price'])
    except Exception as e:
        print(f"Binance failed: {e}")
    
    # Ultimate fallback
    print("WARNING: Using fallback price of $0.25")
    return 0.25

# ==================== WALLET STATE MANAGER ====================

def load_previous_wallet_state():
    """Load the most recent wallet state"""
    if WALLET_STATE_FILE.exists():
        with open(WALLET_STATE_FILE, 'r') as f:
            state = json.load(f)
            print(f"✓ Loaded previous wallet state from {state.get('date', 'unknown')}")
            return state
    
    # Initialize empty state
    print("✓ No previous state found, initializing empty")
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
    
    print(f"✓ Saved wallet state to {WALLET_STATE_FILE}")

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
    
    print(f"✓ Appended snapshot to {DAILY_SNAPSHOTS_FILE}")

# ==================== HISTORICAL MAX TRACKER ====================

def load_historical_max():
    """Load historical max values"""
    if HISTORICAL_MAX_FILE.exists():
        with open(HISTORICAL_MAX_FILE, 'r') as f:
            data = json.load(f)
            print(f"✓ Loaded historical max: TRX={data['trx']['amount']}, USDT={data['usdt']['amount']}")
            return data
    
    # Initialize with known values
    print("✓ Initializing historical max with defaults")
    return {
        'trx': {
            'amount': 200.0,
            'date': '2024-12-22'
        },
        'usdt': {
            'amount': 70.0,
            'date': '2024-12-22'
        }
    }

def check_and_update_historical_max(crypto_df, date):
    """
    Check for new maximums and update if found
    Returns: (historical_max_dict, was_updated_bool)
    """
    historical_max = load_historical_max()
    updated = False
    
    # Check TRX max
    trx_data = crypto_df[(crypto_df['Currency'] == 'TRX') & 
                         (crypto_df['Network'].str.contains('Tron', case=False, na=False))]
    if not trx_data.empty:
        max_trx = trx_data['Crypto Amount'].max()
        if max_trx > historical_max['trx']['amount']:
            print(f"🎉 NEW TRX MAX: {max_trx:.6f} (previous: {historical_max['trx']['amount']:.6f})")
            historical_max['trx'] = {
                'amount': float(max_trx),
                'date': date.isoformat()
            }
            updated = True
    
    # Check USDT max
    usdt_data = crypto_df[(crypto_df['Currency'] == 'USDT') & 
                          (crypto_df['Network'].str.contains('Tron', case=False, na=False))]
    if not usdt_data.empty:
        max_usdt = usdt_data['Crypto Amount'].max()
        if max_usdt > historical_max['usdt']['amount']:
            print(f"🎉 NEW USDT MAX: {max_usdt:.6f} (previous: {historical_max['usdt']['amount']:.6f})")
            historical_max['usdt'] = {
                'amount': float(max_usdt),
                'date': date.isoformat()
            }
            updated = True
    
    # Save if updated
    if updated:
        with open(HISTORICAL_MAX_FILE, 'w') as f:
            json.dump(historical_max, f, indent=2)
        print(f"✓ Updated historical max saved")
    else:
        print(f"✓ No new historical max detected")
    
    return historical_max, updated

# ==================== TRANSACTION PROCESSOR ====================

def load_excel_transactions(file_path):
    """Load Excel and extract crypto transaction data"""
    print(f"Loading transactions from: {file_path}")
    df = pd.read_excel(file_path)
    
    # Extract columns (0-based indexing)
    # Column 8 = Crypto Currency (TRX, USDT, etc.)
    # Column 9 = Crypto Network (Tron, Ethereum, etc.)
    # Column 11 = Dollar Received Amount
    # Column 12 = Crypto Amount
    
    currency = df.iloc[:, 8]
    networks = df.iloc[:, 9]
    dollar_amounts = df.iloc[:, 11]
    crypto_amount = df.iloc[:, 12]
    
    crypto_df = pd.DataFrame({
        'Currency': currency,
        'Network': networks,
        'Crypto Amount': crypto_amount,
        'Dollar Amount': dollar_amounts
    })
    
    print(f"✓ Loaded {len(crypto_df)} transactions")
    return crypto_df

def calculate_tron_ts_totals(crypto_df):
    """
    Calculate TS (Transaction System) totals for Tron network ONLY
    CRITICAL: Returns separate TRX and USDT, NO MIXING
    """
    tron_df = crypto_df[crypto_df['Network'].str.contains('Tron', case=False, na=False)]
    
    # TRX calculations
    trx_df = tron_df[tron_df['Currency'] == 'TRX']
    ts_trx = float(trx_df['Crypto Amount'].sum()) if not trx_df.empty else 0.0
    ts_trx_count = len(trx_df)
    ts_trx_usd = float(trx_df['Dollar Amount'].sum()) if not trx_df.empty else 0.0
    
    # USDT calculations
    usdt_df = tron_df[tron_df['Currency'] == 'USDT']
    ts_usdt = float(usdt_df['Crypto Amount'].sum()) if not usdt_df.empty else 0.0
    ts_usdt_count = len(usdt_df)
    ts_usdt_usd = float(usdt_df['Dollar Amount'].sum()) if not usdt_df.empty else 0.0
    
    print(f"✓ Tron TS Totals: TRX={ts_trx:.6f} ({ts_trx_count} txs, ${ts_trx_usd:.2f}), USDT={ts_usdt:.6f} ({ts_usdt_count} txs, ${ts_usdt_usd:.2f})")
    
    return {
        'trx': ts_trx,
        'trx_count': ts_trx_count,
        'trx_usd': ts_trx_usd,
        'usdt': ts_usdt,
        'usdt_count': ts_usdt_count,
        'usdt_usd': ts_usdt_usd,
        'total_usd': ts_trx_usd + ts_usdt_usd
    }

# ==================== WALLET FETCHER ====================

def fetch_current_tron_wallet():
    """Fetch current TRX and USDT balance from TronScan API"""
    endpoint = f"https://apilist.tronscanapi.com/api/account?address={TRON_WALLET}"
    headers = {
        "TRON-PRO-API-KEY": TRON_API_KEY,
        "Accept": "application/json"
    }
    
    print(f"Fetching wallet from TronScan API...")
    
    try:
        response = requests.get(endpoint, headers=headers, timeout=15)
        
        if response.status_code != 200:
            raise Exception(f"API returned {response.status_code}")
        
        data = response.json()
        
        # Extract TRX balance
        trx_raw = float(data.get('balance', 0))
        current_trx = trx_raw / 1_000_000  # Convert from sun to TRX
        
        # Extract USDT balance
        current_usdt = 0.0
        for token in data.get('trc20token_balances', []):
            # USDT contract: TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t
            if 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t' in token.get('tokenId', '') or \
               token.get('tokenAbbr') == 'USDT':
                raw = float(token.get('balance', 0))
                decimals = int(token.get('tokenDecimal', 6))
                current_usdt = raw / (10 ** decimals)
                break
        
        print(f"✓ Wallet fetched: TRX={current_trx:.6f}, USDT={current_usdt:.6f}")
        
        return {
            'trx': current_trx,
            'usdt': current_usdt,
            'success': True
        }
        
    except Exception as e:
        print(f"✗ ERROR fetching wallet: {e}")
        return {
            'trx': 0.0,
            'usdt': 0.0,
            'success': False,
            'error': str(e)
        }

# ==================== WITHDRAWAL TRACKER ====================

def get_withdrawals_for_date(date):
    """
    Returns withdrawal data for a given date
    CRITICAL: TRX and USDT remain separate, NEVER mixed
    
    TODO: Implement actual withdrawal tracking from file/database
    For now, returns zeros as per current system
    """
    # Placeholder - extend this to read from withdrawal log
    return {
        'trx': 0.0,
        'usdt': 0.0,
        'trx_block': '-',
        'usdt_block': '-'
    }

# ==================== REPORT GENERATORS ====================

def generate_report_1_multi_chain(crypto_df, report_date):
    """
    REPORT 1: Full Multi-Chain Crypto Deposit Report
    Shows all incoming crypto transactions grouped by Symbol and Network
    """
    print("\n" + "="*60)
    print("GENERATING REPORT 1: Multi-Chain Crypto Deposit Report")
    print("="*60)
    
    report = f"Report Date : {report_date.strftime('%Y/%m/%d')}\n"
    report += "--------------------------------------------\n"
    
    # Group by Currency and Network
    grouped = crypto_df.groupby(['Currency', 'Network'])
    
    for (currency, network), group in grouped:
        total_crypto = group['Crypto Amount'].sum()
        total_dollar = group['Dollar Amount'].sum()
        total_txs = len(group)
        
        report += f"Symbol : {currency} - {network}\n"
        report += f"Total Amount : {total_crypto:.8f}  (${total_dollar:.2f})\n"
        report += f"Total Txs : {total_txs}\n"
        report += "-------------------------\n"
    
    report += "--------------------------------------------"
    
    # Save to file
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report1_multichain.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report)
    
    print(f"✓ Report 1 saved to: {report_file}")
    print("\n" + report)
    
    return report

def generate_report_2_tron_deposits(crypto_df, report_date, historical_max, new_max_detected):
    """
    REPORT 2: Tron-Only Deposit + Historical Max Report
    Shows Tron deposits and tracks historical maximums
    """
    print("\n" + "="*60)
    print("GENERATING REPORT 2: Tron-Only Deposit + Historical Max")
    print("="*60)
    
    # Filter to Tron only
    tron_df = crypto_df[crypto_df['Network'].str.contains('Tron', case=False, na=False)]
    
    # Group by Currency within Tron
    grouped = tron_df.groupby('Currency')
    
    # Calculate total deposit value
    total_deposit_usd = tron_df['Dollar Amount'].sum()
    
    report = f"Report Date : {report_date.strftime('%Y-%m-%d')}\n"
    report += "-------------------------\n\n"
    report += f"TOTAL CRYPTO DEPOSIT: ${total_deposit_usd:,.3f}\n\n"
    
    for currency, group in grouped:
        total_crypto = group['Crypto Amount'].sum()
        total_dollar = group['Dollar Amount'].sum()
        total_txs = len(group)
        
        report += f"Symbol : {currency} - Tron\n"
        report += f"Total Amount : {total_crypto:.8f}  (${total_dollar:.2f})\n"
        report += f"Total Txs : {total_txs}\n"
        report += "-------------------------\n"
    
    report += "\n—————————————————————\n"
    report += f"Symbol: TRX\n"
    report += f"COUNT MAX = {historical_max['trx']['amount']:.0f}\n"
    report += "——————————\n"
    report += f"Symbol: USDT\n"
    report += f"COUNT MAX = {historical_max['usdt']['amount']:.0f}\n\n"
    
    if new_max_detected:
        report += f"🎉 NEW MAXIMUM DETECTED on {report_date.strftime('%d %b').upper()}!\n"
    else:
        # Extract date from historical max
        max_date_str = historical_max['trx']['date']
        max_date = datetime.datetime.fromisoformat(max_date_str).strftime('%d %b').upper()
        report += f"The max is still same as {max_date}"
    
    # Save to file
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report2_tron_deposits.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report)
    
    print(f"✓ Report 2 saved to: {report_file}")
    print("\n" + report)
    
    return report

def generate_report_3_wallet_forensic(report_date, current_wallet, previous_state, 
                                     ts_data, withdrawals, trx_price):
    """
    REPORT 3: Final Tron Wallet Forensic Report
    This is the main audit report with full accounting logic
    CRITICAL: Preserves all accounting rules - asset separation, negatives allowed
    """
    print("\n" + "="*60)
    print("GENERATING REPORT 3: Tron Wallet Forensic Report")
    print("="*60)
    
    # Extract current values
    curr_trx = current_wallet['trx']
    curr_usdt = current_wallet['usdt']
    curr_trx_usd = curr_trx * trx_price
    curr_usdt_usd = curr_usdt  # USDT is pegged to USD
    curr_total_usd = curr_trx_usd + curr_usdt_usd
    curr_total_trx_equiv = curr_trx + (curr_usdt / trx_price if trx_price > 0 else 0)
    
    # Extract previous values
    prev_trx = previous_state.get('trx', 0.0)
    prev_usdt = previous_state.get('usdt', 0.0)
    prev_total_trx = previous_state.get('total_trx_equiv', 0.0)
    prev_total_usd = previous_state.get('total_usd', 0.0)
    
    # TS values
    ts_trx = ts_data['trx']
    ts_usdt = ts_data['usdt']
    ts_trx_usd = ts_data['trx_usd']
    ts_usdt_usd = ts_data['usdt_usd']
    
    # Withdrawal values
    wd_trx = withdrawals['trx']
    wd_usdt = withdrawals['usdt']
    
    # Calculate TS total in TRX equivalent (INFORMATIONAL ONLY)
    ts_usdt_in_trx = ts_usdt / trx_price if trx_price > 0 else 0
    ts_total_trx_equiv = ts_trx + ts_usdt_in_trx
    
    # Calculate withdrawal total in TRX equivalent (INFORMATIONAL ONLY)
    wd_usdt_in_trx = wd_usdt / trx_price if trx_price > 0 else 0
    wd_total_trx_equiv = wd_trx + wd_usdt_in_trx
    
    # NET CALCULATION (FORENSIC TRUTH LAYER)
    # CRITICAL: TRX - TRX, USDT - USDT, negatives are VALID
    net_trx = ts_trx - wd_trx
    net_usdt = ts_usdt - wd_usdt
    
    # RECALCULATED WALLET (Reality Check)
    recalc_trx = prev_trx + net_trx
    recalc_usdt = prev_usdt + net_usdt
    
    # Format dates
    today_str = report_date.strftime("%d %b").upper()
    prev_date = report_date - datetime.timedelta(days=1)
    prev_str = prev_date.strftime("%d %b").upper()
    
    # Build report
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
    report += f"Total: {ts_total_trx_equiv:,.6f} TRX (${ts_trx_usd + ts_usdt_usd:,.2f})\n"
    report += f"TRX: {ts_trx:,.6f} TRX\n"
    report += f"USDT: {ts_usdt:,.6f} USDT ({ts_usdt_in_trx:,.2f} TRX)\n"
    report += "———————\n"
    report += f"💸 Withdrawals up to {prev_str}\n"
    report += f"Total: {wd_total_trx_equiv:,.6f} TRX\n"
    report += f"TRX: {wd_trx:,.6f} TRX Block: {withdrawals['trx_block']}\n"
    report += f"USDT: {wd_usdt:,.6f} USDT Block: {withdrawals['usdt_block']}\n"
    report += "—————————\n"
    report += "📉 TS Calculation – Withdrawals\n"
    report += f"TRX: {net_trx:,.6f} TRX\n"
    report += f"USDT: {net_usdt:,.6f} USDT\n"
    report += "—————————\n"
    report += "🧾 Recalculated Wallet\n"
    report += f"TRX: {recalc_trx:,.6f} TRX\n"
    report += f"USDT: {recalc_usdt:,.6f} USDT\n"
    
    # Verification (optional - can add if needed)
    tolerance = 0.01
    trx_match = abs(curr_trx - recalc_trx) < tolerance
    usdt_match = abs(curr_usdt - recalc_usdt) < tolerance
    
    if trx_match and usdt_match:
        report += "\n✅ Verification: Recalculated matches Wallet Now"
    else:
        report += "\n⚠️  Verification: DISCREPANCY DETECTED"
        report += f"\n   TRX diff: {curr_trx - recalc_trx:,.6f}"
        report += f"\n   USDT diff: {curr_usdt - recalc_usdt:,.6f}"
    
    # Save to file
    report_file = REPORTS_DIR / f"{report_date.isoformat()}_report3_wallet_forensic.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report)
    
    print(f"✓ Report 3 saved to: {report_file}")
    print("\n" + report)
    
    return report

# ==================== TELEGRAM BOT ====================

def send_telegram_message(message, parse_mode=None):
    """
    Send message via Telegram Bot API
    Returns True if successful, False otherwise
    Does not stop execution on failure
    """
    if TELEGRAM_BOT_TOKEN == "PUT_YOUR_TOKEN_HERE" or TELEGRAM_CHAT_ID == "PUT_CHAT_ID_HERE":
        print("⚠️  Telegram credentials not configured, skipping send")
        return False
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    
    payload = {
        'chat_id': TELEGRAM_CHAT_ID,
        'text': message
    }
    
    if parse_mode:
        payload['parse_mode'] = parse_mode
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        
        if response.status_code == 200:
            print(f"✓ Telegram message sent successfully")
            return True
        else:
            print(f"⚠️  Telegram send failed: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"⚠️  Telegram send error: {e}")
        return False

def get_last_update_id():
    """Get the last processed update ID"""
    if LAST_UPDATE_ID_FILE.exists():
        with open(LAST_UPDATE_ID_FILE, 'r') as f:
            return int(f.read().strip())
    return 0

def save_last_update_id(update_id):
    """Save the last processed update ID"""
    with open(LAST_UPDATE_ID_FILE, 'w') as f:
        f.write(str(update_id))

def download_telegram_file(file_id, save_path):
    """
    Download a file from Telegram servers
    Returns True if successful, False otherwise
    """
    if TELEGRAM_BOT_TOKEN == "PUT_YOUR_TOKEN_HERE":
        print("⚠️  Telegram bot token not configured")
        return False
    
    try:
        # Get file path
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getFile"
        params = {'file_id': file_id}
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code != 200:
            print(f"✗ Failed to get file info: {response.status_code}")
            return False
        
        file_path = response.json()['result']['file_path']
        
        # Download file
        download_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_path}"
        file_response = requests.get(download_url, timeout=30)
        
        if file_response.status_code != 200:
            print(f"✗ Failed to download file: {file_response.status_code}")
            return False
        
        # Save file
        with open(save_path, 'wb') as f:
            f.write(file_response.content)
        
        print(f"✓ File downloaded to: {save_path}")
        return True
        
    except Exception as e:
        print(f"✗ Error downloading file: {e}")
        return False

def check_for_excel_file():
    """
    Check Telegram for new Excel file uploads
    Returns file path if found, None otherwise
    """
    if TELEGRAM_BOT_TOKEN == "PUT_YOUR_TOKEN_HERE":
        print("⚠️  Telegram bot token not configured, cannot check for files")
        return None
    
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
        
        # Get updates after last processed ID
        last_id = get_last_update_id()
        params = {'offset': last_id + 1, 'timeout': 30}
        
        response = requests.get(url, params=params, timeout=35)
        
        if response.status_code != 200:
            print(f"⚠️  Failed to get updates: {response.status_code}")
            return None
        
        updates = response.json().get('result', [])
        
        if not updates:
            print("No new messages")
            return None
        
        # Process updates in order
        for update in updates:
            update_id = update['update_id']
            
            # Check if message contains a document
            if 'message' in update and 'document' in update['message']:
                message = update['message']
                document = message['document']
                file_name = document.get('file_name', '')
                
                # Check if it's an Excel file
                if file_name.endswith('.xlsx') or file_name.endswith('.xls'):
                    file_id = document['file_id']
                    
                    # Save to uploads directory with timestamp
                    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                    save_path = UPLOADS_DIR / f"{timestamp}_{file_name}"
                    
                    print(f"\n📥 Excel file received: {file_name}")
                    send_telegram_message("📥 Excel file received! Processing...")
                    
                    # Download the file
                    if download_telegram_file(file_id, save_path):
                        # Update last processed ID
                        save_last_update_id(update_id)
                        
                        return str(save_path)
                    else:
                        send_telegram_message("✗ Failed to download file. Please try again.")
                        save_last_update_id(update_id)
                        return None
            
            # Update last ID even if not a file
            save_last_update_id(update_id)
        
        print("No Excel files in recent messages")
        return None
        
    except Exception as e:
        print(f"✗ Error checking for files: {e}")
        return None

def wait_for_excel_file(timeout_seconds=300):
    """
    Wait for user to send Excel file via Telegram
    Polls for updates every 5 seconds
    Returns file path if found within timeout, None otherwise
    """
    print("\n" + "="*60)
    print("WAITING FOR EXCEL FILE VIA TELEGRAM")
    print("="*60)
    print(f"Timeout: {timeout_seconds} seconds")
    
    send_telegram_message(
        "📊 Please send the crypto transactions Excel file (.xlsx or .xls)\n\n"
        "The file should contain transaction data with columns:\n"
        "- Column 8: Crypto Currency (TRX, USDT, etc.)\n"
        "- Column 9: Network (Tron, Ethereum, etc.)\n"
        "- Column 11: Dollar Amount\n"
        "- Column 12: Crypto Amount"
    )
    
    start_time = time.time()
    check_interval = 5  # seconds
    
    while (time.time() - start_time) < timeout_seconds:
        print(f"Checking for files... ({int(time.time() - start_time)}s elapsed)")
        
        file_path = check_for_excel_file()
        
        if file_path:
            print(f"✓ Excel file received: {file_path}")
            return file_path
        
        time.sleep(check_interval)
    
    print(f"✗ Timeout reached ({timeout_seconds}s). No file received.")
    send_telegram_message("⏱️ Timeout: No Excel file received. Please run the bot again and send the file.")
    return None

def send_reports_via_telegram(report1, report2, report3, date):
    """Send all three reports via Telegram"""
    print("\n" + "="*60)
    print("SENDING REPORTS VIA TELEGRAM")
    print("="*60)
    
    date_str = date.strftime("%d %b %Y").upper()
    
    # Send Report 1 (summary)
    msg1 = f"📊 REPORT 1: Multi-Chain Deposits - {date_str}\n\n"
    # Take first 500 chars as summary
    msg1 += report1[:500] + "..." if len(report1) > 500 else report1
    send_telegram_message(msg1)
    
    # Send Report 2 (summary)
    msg2 = f"🔹 REPORT 2: Tron Deposits + Max - {date_str}\n\n"
    msg2 += report2[:500] + "..." if len(report2) > 500 else report2
    send_telegram_message(msg2)
    
    # Send Report 3 (full text)
    msg3 = f"📈 REPORT 3: Tron Wallet Forensic - {date_str}\n\n"
    msg3 += report3
    send_telegram_message(msg3)
    
    print("✓ Telegram reports sent")

# ==================== MAIN ORCHESTRATOR ====================

def run_daily_accounting_full(target_date=None, excel_file_path=None):
    """
    MAIN ORCHESTRATION FUNCTION
    Runs complete daily accounting cycle with all 3 reports
    Idempotent and restart-safe
    
    If excel_file_path is None, will wait for Telegram upload
    """
    
    print("\n" + "="*80)
    print("FORENSIC TRON WALLET ACCOUNTING SYSTEM - FULL OPERATIONAL RUN")
    print("="*80)
    
    # Setup
    ensure_directories()
    
    if target_date is None:
        target_date = datetime.date.today()
    
    print(f"\nTarget Date: {target_date.isoformat()}")
    print(f"Started at: {datetime.datetime.now().isoformat()}\n")
    
    # ============================================================
    # STEP 1: Get Excel file (via Telegram or parameter)
    # ============================================================
    print("\n" + "="*60)
    print("STEP 1: Obtaining Excel File")
    print("="*60)
    
    if excel_file_path is None:
        # Wait for Telegram upload
        excel_file_path = wait_for_excel_file(timeout_seconds=300)
        
        if excel_file_path is None:
            print("✗ CRITICAL: No Excel file received")
            print("⚠️  Cannot generate Report 1 and Report 2 without transaction data")
            print("✓ Will proceed with Report 3 only (wallet forensic)")
            
            # Skip to Report 3
            crypto_df = None
        else:
            try:
                crypto_df = load_excel_transactions(excel_file_path)
            except Exception as e:
                print(f"✗ ERROR loading Excel: {e}")
                send_telegram_message(f"✗ Error processing Excel file: {e}\n\nPlease check the file format and try again.")
                crypto_df = None
    else:
        # Use provided file path
        try:
            crypto_df = load_excel_transactions(excel_file_path)
        except Exception as e:
            print(f"✗ ERROR loading Excel: {e}")
            crypto_df = None
    
    # ============================================================
    # STEP 2: Fetch TRX price (cached)
    # ============================================================
    print("\n" + "="*60)
    print("STEP 2: Fetching TRX/USD Price")
    print("="*60)
    
    trx_price = fetch_trx_price(target_date)
    
    # ============================================================
    # STEP 3-4: Generate Reports 1 & 2 (if data available)
    # ============================================================
    
    report1 = None
    report2 = None
    ts_data = None
    
    if crypto_df is not None:
        # STEP 3: Calculate Tron TS totals
        print("\n" + "="*60)
        print("STEP 3: Calculating Tron TS Totals")
        print("="*60)
        
        ts_data = calculate_tron_ts_totals(crypto_df)
        
        # STEP 4: Check and update historical max
        print("\n" + "="*60)
        print("STEP 4: Checking Historical Maximums")
        print("="*60)
        
        historical_max, new_max_detected = check_and_update_historical_max(crypto_df, target_date)
        
        # Generate Report 1
        report1 = generate_report_1_multi_chain(crypto_df, target_date)
        
        # Generate Report 2
        report2 = generate_report_2_tron_deposits(crypto_df, target_date, historical_max, new_max_detected)
    else:
        print("\n⚠️  SKIPPING Reports 1 & 2 - No transaction data available")
        send_telegram_message("⚠️ Reports 1 & 2 skipped - no transaction data received")
        
        # Use zeros for TS data
        ts_data = {
            'trx': 0.0,
            'trx_count': 0,
            'trx_usd': 0.0,
            'usdt': 0.0,
            'usdt_count': 0,
            'usdt_usd': 0.0,
            'total_usd': 0.0
        }
    
    # ============================================================
    # STEP 5: Fetch current wallet from blockchain
    # ============================================================
    print("\n" + "="*60)
    print("STEP 5: Fetching Current Wallet from Blockchain")
    print("="*60)
    
    current_wallet = fetch_current_tron_wallet()
    if not current_wallet['success']:
        print(f"✗ FATAL ERROR: Could not fetch wallet - {current_wallet.get('error', 'Unknown')}")
        send_telegram_message(f"✗ FATAL: Cannot fetch wallet from blockchain\n\n{current_wallet.get('error', 'Unknown')}")
        return
    
    # ============================================================
    # STEP 6: Load previous wallet state
    # ============================================================
    print("\n" + "="*60)
    print("STEP 6: Loading Previous Wallet State")
    print("="*60)
    
    previous_state = load_previous_wallet_state()
    
    # ============================================================
    # STEP 7: Get withdrawals
    # ============================================================
    print("\n" + "="*60)
    print("STEP 7: Loading Withdrawal Data")
    print("="*60)
    
    withdrawals = get_withdrawals_for_date(target_date)
    print(f"✓ Withdrawals: TRX={withdrawals['trx']:.6f}, USDT={withdrawals['usdt']:.6f}")
    
    # ============================================================
    # STEP 8: Generate Report 3 (always runs)
    # ============================================================
    
    report3 = generate_report_3_wallet_forensic(
        report_date=target_date,
        current_wallet=current_wallet,
        previous_state=previous_state,
        ts_data=ts_data,
        withdrawals=withdrawals,
        trx_price=trx_price
    )
    
    # ============================================================
    # STEP 9: Save wallet state for next run
    # ============================================================
    print("\n" + "="*60)
    print("STEP 9: Persisting Wallet State")
    print("="*60)
    
    curr_trx = current_wallet['trx']
    curr_usdt = current_wallet['usdt']
    curr_total_trx = curr_trx + (curr_usdt / trx_price if trx_price > 0 else 0)
    curr_total_usd = (curr_trx * trx_price) + curr_usdt
    
    save_wallet_state(
        date=target_date,
        trx=curr_trx,
        usdt=curr_usdt,
        total_trx_equiv=curr_total_trx,
        total_usd=curr_total_usd
    )
    
    # ============================================================
    # STEP 10: Append to daily snapshots
    # ============================================================
    print("\n" + "="*60)
    print("STEP 10: Appending to Historical Snapshots")
    print("="*60)
    
    append_to_snapshots(
        date=target_date,
        trx=curr_trx,
        usdt=curr_usdt,
        total_trx_equiv=curr_total_trx,
        ts_trx=ts_data['trx'],
        ts_usdt=ts_data['usdt'],
        wd_trx=withdrawals['trx'],
        wd_usdt=withdrawals['usdt']
    )
    
    # ============================================================
    # STEP 11: Send reports via Telegram
    # ============================================================
    
    if report1 and report2:
        send_reports_via_telegram(report1, report2, report3, target_date)
    else:
        # Send only Report 3
        print("\n" + "="*60)
        print("SENDING REPORT 3 VIA TELEGRAM")
        print("="*60)
        
        date_str = target_date.strftime("%d %b %Y").upper()
        msg3 = f"📈 REPORT 3: Tron Wallet Forensic - {date_str}\n\n"
        msg3 += report3
        send_telegram_message(msg3)
    
    # ============================================================
    # COMPLETION
    # ============================================================
    print("\n" + "="*80)
    print("✅ DAILY ACCOUNTING CYCLE COMPLETE")
    print(f"Completed at: {datetime.datetime.now().isoformat()}")
    
    if crypto_df is None:
        print("⚠️  Note: Reports 1 & 2 were not generated (no transaction data)")
    
    print("="*80 + "\n")

# ==================== ENTRY POINT ====================

if __name__ == "__main__":
    # Run for today with Telegram file upload
    run_daily_accounting_full()
    
    # Alternative: Run with specific file path (for testing)
    # run_daily_accounting_full(
    #     target_date=datetime.date(2026, 1, 21),
    #     excel_file_path="path/to/your/file.xlsx"
    # )