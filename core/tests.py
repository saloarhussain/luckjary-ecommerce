import json
from django.test import TestCase
from django.urls import reverse
from accounts.models import CustomUser
from orders.models import Order, OrderItem
from core.models import StorefrontThemeSettings, ContactInquiry
from core.telemetry import get_atelier_live_telemetry


class TelemetryMetricsTests(TestCase):
    def test_order_change_form_handles_deleted_product(self):
        superuser = CustomUser.objects.create_superuser(
            username='admin_check',
            email='admin_check@luckjary.com',
            password='AdminPassword123!',
        )
        order = Order.objects.create(
            order_number='LCK-DELPROD-1',
            email='patron@example.com',
            full_name='Julian Stewart',
            shipping_street='1 St',
            shipping_city='NY',
            shipping_state='NY',
            shipping_zip='10001',
            status='CANCELLED',
            payment_status='PAID',
            subtotal=3450.00,
            total_amount=3450.00,
        )
        OrderItem.objects.create(
            order=order,
            product=None,
            product_name='Archived Bracelet',
            product_sku='LCK-ARCH-1',
            product_image='https://example.com/img.jpg',
            unit_price=3450.00,
            quantity=1,
        )
        self.client.force_login(superuser)
        resp = self.client.get(reverse('admin:orders_order_change', args=[order.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Archived Bracelet')
        self.assertContains(resp, 'LCK-ARCH-1')

    def test_telemetry_excludes_cancelled_and_unpaid_orders(self):
        Order.objects.create(
            order_number='LCK-T1',
            email='a@example.com',
            full_name='A Patron',
            shipping_street='1 St',
            shipping_city='NY',
            shipping_state='NY',
            shipping_zip='10001',
            status='DELIVERED',
            payment_status='PAID',
            subtotal=1000.00,
            total_amount=1000.00,
        )
        Order.objects.create(
            order_number='LCK-T2',
            email='b@example.com',
            full_name='B Patron',
            shipping_street='2 St',
            shipping_city='NY',
            shipping_state='NY',
            shipping_zip='10001',
            status='PROCESSING',
            payment_status='PAID',
            subtotal=2000.00,
            total_amount=2000.00,
        )
        # Paid but cancelled -> must NOT count toward revenue or AOV
        Order.objects.create(
            order_number='LCK-T3',
            email='c@example.com',
            full_name='C Patron',
            shipping_street='3 St',
            shipping_city='NY',
            shipping_state='NY',
            shipping_zip='10001',
            status='CANCELLED',
            payment_status='PAID',
            subtotal=3450.00,
            total_amount=3450.00,
        )
        # Unpaid pending -> must NOT count toward revenue or AOV, MUST count in unfulfilled_count
        Order.objects.create(
            order_number='LCK-T4',
            email='d@example.com',
            full_name='D Patron',
            shipping_street='4 St',
            shipping_city='NY',
            shipping_state='NY',
            shipping_zip='10001',
            status='PENDING',
            payment_status='PENDING',
            subtotal=500.00,
            total_amount=500.00,
        )

        data = get_atelier_live_telemetry(summary_only=False)
        self.assertEqual(data['total_orders'], 4)
        self.assertEqual(data['total_revenue'], '3,000.00')
        self.assertEqual(data['avg_aov'], '1,500.00')
        self.assertEqual(data['pending_count'], 1)
        self.assertEqual(data['processing_count'], 1)
        self.assertEqual(data['unfulfilled_count'], 2)


class HeroSliderTests(TestCase):
    def setUp(self):
        self.superuser = CustomUser.objects.create_superuser(
            username='atelier_admin',
            email='atelier@luckjary.com',
            password='AdminPassword123!',
        )

    def test_default_hero_slider_has_multiple_slides_and_controls(self):
        theme = StorefrontThemeSettings.get_solo()
        hc = theme.get_homepage_content()
        hero = hc['hero']
        self.assertTrue(hero['enabled'])
        self.assertTrue(hero['autoplay'])
        self.assertEqual(hero['autoplay_interval'], 5)
        self.assertEqual(hero['transition_style'], 'fade')
        self.assertTrue(hero['show_arrows'])
        self.assertTrue(hero['show_dots'])
        self.assertTrue(hero['pause_on_hover'])
        self.assertEqual(len(hero['slides']), 3)
        self.assertEqual(hero['slides'][0]['title'], 'Golden Atelier Days')

    def test_legacy_hero_without_slides_preserves_custom_copy_on_slide_one(self):
        theme = StorefrontThemeSettings.get_solo()
        theme.design_tokens_json = {
            'homepage_content': {
                'hero': {
                    'title': 'Royal Diwali Showcase',
                    'offer_highlight': '40% Off',
                }
            }
        }
        theme.save()
        hero = theme.get_homepage_content()['hero']
        self.assertEqual(len(hero['slides']), 3)
        self.assertEqual(hero['slides'][0]['title'], 'Royal Diwali Showcase')
        self.assertEqual(hero['slides'][0]['offer_highlight'], '40% Off')

    def test_admin_api_saves_variable_hero_slides_and_clamps_controls(self):
        self.client.force_login(self.superuser)
        payload = {
            'homepage_content': {
                'hero': {
                    'enabled': True,
                    'autoplay': False,
                    'autoplay_interval': 99,
                    'transition_style': 'slide',
                    'show_arrows': True,
                    'show_dots': False,
                    'pause_on_hover': False,
                    'slides': [
                        {'enabled': True, 'title': 'Slide One', 'offer_highlight': '15% Off', 'cta_text': 'Shop 1', 'cta_url': '/shop/'},
                        {'enabled': False, 'title': 'Hidden Slide Two', 'offer_highlight': '20% Off', 'cta_text': 'Shop 2', 'cta_url': '/shop/'},
                        {'enabled': True, 'title': 'Slide Three', 'offer_highlight': '30% Off', 'cta_text': 'Shop 3', 'cta_url': '/shop/'},
                        {'enabled': True, 'title': 'Slide Four', 'offer_highlight': '40% Off', 'cta_text': 'Shop 4', 'cta_url': '/shop/'},
                    ],
                }
            }
        }
        resp = self.client.post(
            reverse('admin_theme_customize'),
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['status'], 'ok')
        saved_hero = body['settings']['homepage_content']['hero']
        self.assertFalse(saved_hero['autoplay'])
        self.assertEqual(saved_hero['autoplay_interval'], 20)
        self.assertEqual(saved_hero['transition_style'], 'slide')
        self.assertFalse(saved_hero['show_dots'])
        self.assertEqual(len(saved_hero['slides']), 4)

        # Storefront renders only enabled slides (1, 3, 4) and slider controls
        home_resp = self.client.get(reverse('core:home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'id="hero-slider-root"')
        self.assertContains(home_resp, 'Slide One')
        self.assertContains(home_resp, 'Slide Three')
        self.assertContains(home_resp, 'Slide Four')
        self.assertNotContains(home_resp, 'Hidden Slide Two')

    def test_admin_dashboard_renders_hero_slider_controls(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('admin:orders_order_changelist'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Hero Slider Controls & Playback')
        self.assertContains(resp, 'addHeroSlide()')
        self.assertContains(resp, 'previewHeroSlide(')
        self.assertContains(resp, 'hero.autoplay_interval')
        self.assertContains(resp, 'toggleHpVisualEditMode()')
        self.assertContains(resp, 'luckjary_preview_field_update')
        self.assertContains(resp, reverse('admin_homepage_editor'))

    def test_dedicated_homepage_editor_page_renders_fullscreen_studio(self):
        anon_resp = self.client.get(reverse('admin_homepage_editor'))
        self.assertEqual(anon_resp.status_code, 302)

        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('admin_homepage_editor'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'data-hp-studio-mode="dedicated"')
        self.assertContains(resp, 'id="homepagePreviewFrame"')
        self.assertContains(resp, 'toggleHpInspectorDrawer()')
        self.assertContains(resp, 'filterHpSections(')
        self.assertContains(resp, 'toggleHpVisualEditMode()')
        self.assertContains(resp, 'luckjary_preview_field_update')
        self.assertContains(resp, 'saveHomepageContent()')

    def test_builder_preview_renders_direct_inline_editor_and_raw_slide_indices(self):
        theme = StorefrontThemeSettings.get_solo()
        hc = theme.get_homepage_content()
        hc['hero']['slides'][1]['enabled'] = False
        theme.design_tokens_json = {'homepage_content': hc}
        theme.save()

        preview_resp = self.client.get(reverse('core:home') + '?builder_preview=1')
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, 'initPreviewCanvasEditor')
        self.assertContains(preview_resp, 'data-hp-field="hero.slides.0.title"')
        self.assertContains(preview_resp, 'data-hp-field="hero.slides.2.title"')
        self.assertContains(preview_resp, 'data-hp-src="hero.slides.2.image_url"')
        self.assertContains(preview_resp, 'data-hp-href="hero.slides.2.cta_url"')
        self.assertContains(preview_resp, 'data-hp-icon="true"')
        self.assertContains(preview_resp, 'id="carousel-custom-cards"')

        live_resp = self.client.get(reverse('core:home'))
        self.assertEqual(live_resp.status_code, 200)
        self.assertNotContains(live_resp, 'initPreviewCanvasEditor')


class ClientInquiryAdminTests(TestCase):
    def setUp(self):
        self.superuser = CustomUser.objects.create_superuser(
            username='concierge_admin',
            email='concierge@luckjary.com',
            password='AdminPassword123!',
        )
        self.open_inq = ContactInquiry.objects.create(
            name='Aria Sterling',
            email='aria@example.com',
            subject='Bespoke Bridal Ring Consultation',
            message='Looking for a custom 925 silver & solitaire bridal band.',
            is_resolved=False,
        )
        self.resolved_inq = ContactInquiry.objects.create(
            name='Julian Mercer',
            email='julian@example.com',
            subject='Shipping Timeline',
            message='Confirming insured courier delivery window.',
            is_resolved=True,
        )

    def test_sidebar_links_to_client_inquiries_page(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('admin:orders_order_changelist'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, reverse('admin:core_contactinquiry_changelist'))

    def test_client_inquiries_changelist_and_filters_render(self):
        self.client.force_login(self.superuser)
        url = reverse('admin:core_contactinquiry_changelist')
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Client Inquiries')
        self.assertContains(resp, 'Aria Sterling')
        self.assertContains(resp, 'Julian Mercer')
        self.assertContains(resp, f'#INQ-{self.open_inq.pk:03d}')

        open_resp = self.client.get(url + '?is_resolved__exact=0')
        self.assertEqual(open_resp.status_code, 200)
        self.assertContains(open_resp, 'Aria Sterling')
        self.assertNotContains(open_resp, 'Julian Mercer')

    def test_client_inquiry_change_form_add_and_edit(self):
        self.client.force_login(self.superuser)
        add_resp = self.client.get(reverse('admin:core_contactinquiry_add'))
        self.assertEqual(add_resp.status_code, 200)
        self.assertContains(add_resp, 'Log Client Inquiry')

        edit_url = reverse('admin:core_contactinquiry_change', args=[self.open_inq.pk])
        edit_resp = self.client.get(edit_url)
        self.assertEqual(edit_resp.status_code, 200)
        self.assertContains(edit_resp, 'Patron &amp; Consultation Details')
        self.assertContains(edit_resp, 'Aria Sterling')

        post_resp = self.client.post(edit_url, {
            'name': 'Aria Sterling',
            'email': 'aria@example.com',
            'subject': 'Bespoke Bridal Ring Consultation',
            'message': 'Updated consultation notes.',
            'is_resolved': 'on',
        })
        self.assertEqual(post_resp.status_code, 302)
        self.open_inq.refresh_from_db()
        self.assertTrue(self.open_inq.is_resolved)

    def test_toggle_resolved_endpoint_updates_status(self):
        self.client.force_login(self.superuser)
        toggle_url = reverse('admin:core_contactinquiry_toggle_resolved', args=[self.open_inq.pk])
        resp = self.client.post(toggle_url)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'ok')
        self.assertTrue(data['is_resolved'])
        self.assertEqual(data['open_count'], 0)
        self.assertEqual(data['resolved_count'], 2)

    def test_homepage_concierge_section_and_ajax_submission(self):
        home_resp = self.client.get(reverse('core:home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'id="concierge-inquiry"')
        self.assertContains(home_resp, 'id="homeConciergeForm"')
        self.assertContains(home_resp, '#concierge-inquiry')

        ajax_resp = self.client.post(
            reverse('core:contact'),
            data={
                'name': 'Clara Vance',
                'email': 'clara@example.com',
                'subject': 'LUCKJARY Vault Plan (9=10 Scheme)',
                'message': 'Interested in starting a 9=10 monthly vault plan.',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(ajax_resp.status_code, 200)
        self.assertEqual(ajax_resp.json()['status'], 'ok')
        self.assertTrue(ContactInquiry.objects.filter(email='clara@example.com').exists())

        redirect_resp = self.client.post(
            reverse('core:contact'),
            data={
                'name': 'Marcus Vale',
                'email': 'marcus@example.com',
                'subject': 'Fine Jewelry Inquiry',
                'message': 'Looking for custom 925 cuff sizing.',
                'next': '/#concierge-inquiry',
            },
        )
        self.assertRedirects(redirect_resp, '/#concierge-inquiry', fetch_redirect_response=False)
        self.assertTrue(ContactInquiry.objects.filter(email='marcus@example.com').exists())


class HomepageLayoutResizeTests(TestCase):
    def setUp(self):
        self.superuser = CustomUser.objects.create_superuser(
            username='layout_admin',
            email='layout@luckjary.com',
            password='AdminPassword123!',
        )

    def test_layout_order_dimensions_and_element_styles_persist_and_render(self):
        self.client.force_login(self.superuser)
        payload = {
            'homepage_content': {
                'layout': {
                    'section_order': ['concierge', 'hero', 'bento', 'concierge'],
                    'section_gap': 48,
                    'sections': {
                        'hero': {'width_mode': 'boxed', 'max_width': 1200, 'min_height': 540, 'pad_y': 20, 'radius': 16},
                        'carousel': {'columns': 4, 'flip_columns': True},
                        'concierge': {'split': '6-6', 'flip_columns': True},
                    },
                    'element_styles': {
                        'hero.slides.0.title': {'font_size': 64, 'text_align': 'center'},
                        'hero.slides.0.cta_text': {'pad_x': 32, 'pad_y': 14, 'radius': 24},
                    },
                }
            }
        }
        resp = self.client.post(
            reverse('admin_theme_customize'),
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        layout = resp.json()['settings']['homepage_content']['layout']
        self.assertEqual(layout['section_order'][:3], ['concierge', 'hero', 'bento'])
        self.assertEqual(len(layout['section_order']), 8)
        self.assertEqual(layout['section_gap'], 48)
        self.assertEqual(layout['sections']['hero']['min_height'], 540)
        self.assertEqual(layout['sections']['hero']['width_mode'], 'boxed')
        self.assertEqual(layout['sections']['carousel']['columns'], 4)
        self.assertTrue(layout['sections']['carousel']['flip_columns'])
        self.assertEqual(layout['sections']['concierge']['split'], '6-6')
        self.assertEqual(layout['element_styles']['hero.slides.0.title']['font_size'], 64)

        home_resp = self.client.get(reverse('core:home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'id="homepageLayoutData"')
        self.assertContains(home_resp, 'applyHomepageLayout')
        self.assertContains(home_resp, 'data-hp-card="bento.left"')
        self.assertContains(home_resp, 'data-hp-split-grid="bento"')

        preview_resp = self.client.get(reverse('core:home') + '?builder_preview=1')
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, 'hp-section-bar')
        self.assertContains(preview_resp, 'hp-resize-handle')
        self.assertContains(preview_resp, 'hp-card-bar')
        self.assertContains(preview_resp, 'hp-card-resize-w')
        self.assertContains(preview_resp, 'hp-card-resize-h')
        self.assertContains(preview_resp, 'luckjary_preview_undo')
        self.assertContains(preview_resp, 'luckjary_preview_redo')

    def test_card_styles_resize_persistence_and_clamping(self):
        self.client.force_login(self.superuser)
        payload = {
            'homepage_content': {
                'layout': {
                    'card_styles': {
                        'bento.left': {'split_pct': 88, 'height': 1200, 'pad': 90, 'radius': 80},
                        'bento.top_right': {'width_pct': 10, 'height': 260, 'pad': 16, 'radius': 8},
                        'price_and_personalised.personalised': {'col_span': 1, 'height': 320},
                        'bad key!': {'width_pct': 50},
                    }
                }
            }
        }
        resp = self.client.post(
            reverse('admin_theme_customize'),
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        cs = resp.json()['settings']['homepage_content']['layout']['card_styles']
        self.assertNotIn('bad key!', cs)
        self.assertEqual(cs['bento.left']['split_pct'], 75)
        self.assertEqual(cs['bento.left']['height'], 900)
        self.assertEqual(cs['bento.left']['pad'], 64)
        self.assertEqual(cs['bento.left']['radius'], 48)
        self.assertEqual(cs['bento.top_right']['width_pct'], 25)
        self.assertEqual(cs['bento.top_right']['height'], 260)
        self.assertEqual(cs['price_and_personalised.personalised']['col_span'], 2)

        home_resp = self.client.get(reverse('core:home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'bento.top_right')

        editor_resp = self.client.get(reverse('admin_homepage_editor'))
        self.assertEqual(editor_resp.status_code, 200)
        self.assertContains(editor_resp, 'id="hpDrawerResizer"')
        self.assertContains(editor_resp, 'id="hpUndoBtn"')
        self.assertContains(editor_resp, 'id="hpRedoBtn"')
        self.assertContains(editor_resp, 'undoHomepageChange()')
        self.assertContains(editor_resp, 'redoHomepageChange()')
        self.assertContains(editor_resp, 'moveHpSectionOrder')
        self.assertContains(editor_resp, 'resetHomepageLayout')
