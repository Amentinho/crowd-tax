//! Verdict guard: publish a check's verdict for a pool, and let any
//! transaction refuse to continue on it.
//!
//! Each publisher has its own records, at the program address
//! ["verdict", publisher, pool], so nobody can write another publisher's
//! verdicts and a consumer chooses whom to trust.
//!
//!   Publish  [0, stance]                       publisher signs and pays rent
//!   Guard    [1, max_age_secs u32 LE, require_evidence]
//!
//! Put Guard in front of a swap in the same transaction: if the verdict is
//! CAUTION, missing or too old, the whole transaction fails.

use solana_program::{
    account_info::{next_account_info, AccountInfo},
    clock::Clock,
    entrypoint::ProgramResult,
    msg,
    program::{invoke, invoke_signed},
    program_error::ProgramError,
    pubkey::Pubkey,
    rent::Rent,
    system_instruction, system_program,
    sysvar::Sysvar,
};

pub const NO_RED_FLAGS: u8 = 0;
pub const CAUTION: u8 = 1;
pub const NO_EVIDENCE: u8 = 2;

/// [version, stance, published_at i64 LE]
pub const LEN: usize = 10;
const VERSION: u8 = 1;
const SEED: &[u8] = b"verdict";

pub const ERR_CAUTION: u32 = 1;
pub const ERR_STALE: u32 = 2;
pub const ERR_NO_VERDICT: u32 = 3;
pub const ERR_NO_EVIDENCE: u32 = 4;

/// The guard's decision, kept pure so it can be unit tested.
pub fn judge(data: &[u8], now: i64, max_age: u32, require_evidence: bool) -> Result<(), u32> {
    if data.len() != LEN || data[0] != VERSION {
        return Err(ERR_NO_VERDICT);
    }
    let published = i64::from_le_bytes(data[2..10].try_into().unwrap());
    if now.saturating_sub(published) > i64::from(max_age) {
        return Err(ERR_STALE);
    }
    match data[1] {
        CAUTION => Err(ERR_CAUTION),
        NO_EVIDENCE if require_evidence => Err(ERR_NO_EVIDENCE),
        _ => Ok(()),
    }
}

#[cfg(not(feature = "no-entrypoint"))]
solana_program::entrypoint!(process);

pub fn process(program_id: &Pubkey, accounts: &[AccountInfo], input: &[u8]) -> ProgramResult {
    match input {
        [0, stance] if *stance <= NO_EVIDENCE => publish(program_id, accounts, *stance),
        [1, a, b, c, d, require] => {
            guard(program_id, accounts, u32::from_le_bytes([*a, *b, *c, *d]), *require != 0)
        }
        _ => Err(ProgramError::InvalidInstructionData),
    }
}

/// Accounts: publisher (signer, writable), pool, verdict (writable), system program.
fn publish(program_id: &Pubkey, accounts: &[AccountInfo], stance: u8) -> ProgramResult {
    let iter = &mut accounts.iter();
    let publisher = next_account_info(iter)?;
    let pool = next_account_info(iter)?;
    let verdict = next_account_info(iter)?;
    let system = next_account_info(iter)?;
    if !publisher.is_signer {
        return Err(ProgramError::MissingRequiredSignature);
    }
    if !system_program::check_id(system.key) {
        return Err(ProgramError::IncorrectProgramId);
    }
    let (address, bump) =
        Pubkey::find_program_address(&[SEED, publisher.key.as_ref(), pool.key.as_ref()], program_id);
    if address != *verdict.key {
        return Err(ProgramError::InvalidSeeds);
    }
    if verdict.owner != program_id {
        let seeds: &[&[u8]] = &[SEED, publisher.key.as_ref(), pool.key.as_ref(), &[bump]];
        let needed = Rent::get()?.minimum_balance(LEN).saturating_sub(verdict.lamports());
        // transfer + allocate + assign still works if someone sent lamports first
        if needed > 0 {
            invoke(
                &system_instruction::transfer(publisher.key, verdict.key, needed),
                &[publisher.clone(), verdict.clone(), system.clone()],
            )?;
        }
        invoke_signed(
            &system_instruction::allocate(verdict.key, LEN as u64),
            &[verdict.clone(), system.clone()],
            &[seeds],
        )?;
        invoke_signed(
            &system_instruction::assign(verdict.key, program_id),
            &[verdict.clone(), system.clone()],
            &[seeds],
        )?;
    }
    let mut data = verdict.try_borrow_mut_data()?;
    data[0] = VERSION;
    data[1] = stance;
    data[2..10].copy_from_slice(&Clock::get()?.unix_timestamp.to_le_bytes());
    msg!("verdict published: stance {}", stance);
    Ok(())
}

/// Accounts: publisher, pool, verdict.
fn guard(program_id: &Pubkey, accounts: &[AccountInfo], max_age: u32, require: bool) -> ProgramResult {
    let iter = &mut accounts.iter();
    let publisher = next_account_info(iter)?;
    let pool = next_account_info(iter)?;
    let verdict = next_account_info(iter)?;
    let (address, _) =
        Pubkey::find_program_address(&[SEED, publisher.key.as_ref(), pool.key.as_ref()], program_id);
    if address != *verdict.key {
        return Err(ProgramError::InvalidSeeds);
    }
    if verdict.owner != program_id {
        msg!("guard: no verdict for this pool");
        return Err(ProgramError::Custom(ERR_NO_VERDICT));
    }
    let data = verdict.try_borrow_data()?;
    judge(&data, Clock::get()?.unix_timestamp, max_age, require).map_err(|code| {
        msg!("guard: refused with code {}", code);
        ProgramError::Custom(code)
    })?;
    msg!("guard: passed");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn record(stance: u8, at: i64) -> Vec<u8> {
        let mut d = vec![VERSION, stance];
        d.extend_from_slice(&at.to_le_bytes());
        d
    }

    #[test]
    fn passes_only_fresh_non_caution() {
        assert_eq!(judge(&record(NO_RED_FLAGS, 100), 150, 60, true), Ok(()));
        assert_eq!(judge(&record(CAUTION, 100), 150, 60, false), Err(ERR_CAUTION));
        assert_eq!(judge(&record(NO_RED_FLAGS, 100), 161, 60, false), Err(ERR_STALE));
        assert_eq!(judge(&record(NO_EVIDENCE, 100), 150, 60, false), Ok(()));
        assert_eq!(judge(&record(NO_EVIDENCE, 100), 150, 60, true), Err(ERR_NO_EVIDENCE));
        assert_eq!(judge(&[], 150, 60, false), Err(ERR_NO_VERDICT));
    }
}
