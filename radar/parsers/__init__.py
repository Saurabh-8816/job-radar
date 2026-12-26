from . import breezy, cms_posts, cspdcl, govt_feeds, institute_feeds, job_titles, linkedin_jobs, rrb_updates, s3waas, saral, servicesetu, sitemap, spa_bundle, sric_kgp, watch

PARSERS = {"s3waas": s3waas.parse, "watch": watch.parse, "servicesetu": servicesetu.parse,
           "sitemap": sitemap.parse, "cspdcl": cspdcl.parse,
           "saral": saral.parse, "sric_kgp": sric_kgp.parse,
           "spa_bundle": spa_bundle.parse, "cms_posts": cms_posts.parse,
           "job_titles": job_titles.parse, "breezy": breezy.parse,
           "linkedin_jobs": linkedin_jobs.parse,
           "rrb_updates": rrb_updates.parse,
           "iitd_projects": institute_feeds.iitd, "iith_jobs": institute_feeds.iith,
           "nitd_announcements": institute_feeds.nitd, "kgp_faculty": institute_feeds.kgp_faculty,
           "upsc_adverts": govt_feeds.upsc, "navodaya": govt_feeds.navodaya,
           "wapcos_careers": govt_feeds.wapcos, "nirdpr_ors": govt_feeds.nirdpr}


def parse(source, html: str, page_url: str):
    return PARSERS[source.kind](html, page_url, source)
