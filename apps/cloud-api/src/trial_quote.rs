use std::collections::BTreeSet;

use axum::{Json, extract::rejection::JsonRejection};
use serde::{Deserialize, Serialize};

use crate::CloudError;

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "UPPERCASE")]
pub(crate) enum Currency {
    Usd,
    Cny,
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Deserialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum ProjectModule {
    Dev,
    Test,
    Preview,
    Deploy,
    ProjectTemplate,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub(crate) enum TrialQuoteRequest {
    Project {
        currency: Currency,
        seats: u32,
        modules: Vec<ProjectModule>,
    },
    Traffic {
        currency: Currency,
        gigabytes: u32,
    },
}

#[derive(Serialize)]
pub(crate) struct TrialQuote {
    currency: Currency,
    amount_minor: u64,
}

impl Currency {
    fn price(self, usd: u64, cny: u64) -> u64 {
        match self {
            Self::Usd => usd,
            Self::Cny => cny,
        }
    }
}

fn quote(req: TrialQuoteRequest) -> Result<TrialQuote, CloudError> {
    match req {
        TrialQuoteRequest::Project {
            currency,
            seats,
            modules,
        } => {
            if !(1..=1_000).contains(&seats) || modules.is_empty() {
                return Err(CloudError::BadRequest(
                    "试算需选择 1–1000 个席位和至少一项权限。".into(),
                ));
            }
            let modules: BTreeSet<_> = modules.into_iter().collect();
            let per_seat = currency.price(200, 1_400)
                + modules
                    .iter()
                    .map(|module| match module {
                        ProjectModule::Dev => currency.price(150, 1_000),
                        ProjectModule::Test | ProjectModule::Preview => currency.price(100, 700),
                        ProjectModule::Deploy => currency.price(200, 1_400),
                        ProjectModule::ProjectTemplate => currency.price(100, 700),
                    })
                    .sum::<u64>();
            let template_base = if modules.contains(&ProjectModule::ProjectTemplate) {
                currency.price(300, 2_000)
            } else {
                0
            };
            Ok(TrialQuote {
                currency,
                amount_minor: u64::from(seats) * per_seat + template_base,
            })
        }
        TrialQuoteRequest::Traffic {
            currency,
            gigabytes,
        } => {
            if !(1..=100_000).contains(&gigabytes) {
                return Err(CloudError::BadRequest(
                    "试算流量需为 1–100,000 GB 的整数。".into(),
                ));
            }
            Ok(TrialQuote {
                currency,
                amount_minor: u64::from(gigabytes) * currency.price(20, 150),
            })
        }
    }
}

pub(crate) async fn trial_quote(
    input: Result<Json<TrialQuoteRequest>, JsonRejection>,
) -> Result<Json<TrialQuote>, CloudError> {
    let Json(request) = input.map_err(|_| CloudError::BadRequest("试算请求格式无效。".into()))?;
    quote(request).map(Json)
}
