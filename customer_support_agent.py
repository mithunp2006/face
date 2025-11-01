import os
import json
import re 
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

class CustomerSupportAgent:
    def __init__(self, db_module, mail_instance=None):
        self.db = db_module
        self.mail = mail_instance
        self.conversation_context = {}
        
        # FAQ database with comprehensive answers
        self.faq_database = {
            'payment': {
                'keywords': ['payment', 'pay', 'money', 'cash', 'card', 'upi', 'paytm'],
                'answer': "💳 **Payment Methods**\n\n• Cash on Pickup\n• UPI Payment\n• Card Payment\n• Digital Wallets\n\n**Payment is made when you collect your order from the shop.**\n\n**Ready to order? Just say 'place order'!**"
            },
            'timing': {
                'keywords': ['timing', 'time', 'hours', 'open', 'close', 'schedule'],
                'answer': "🕒 **Service Hours**\n\n• Order placement: 24/7 through chat\n• Shop timings: Varies by shop\n• Pickup times: As per shop availability\n\n**Want to find shop timings? Say 'find shops'!**"
            },
            'cancel': {
                'keywords': ['cancel', 'cancellation', 'refund', 'return'],
                'answer': "❌ **Order Cancellation**\n\n• Contact shop directly for cancellation\n• Cancellation depends on order status\n• Refunds processed as per shop policy\n\n**Need to track your order? Say 'track order'!**"
            },
            'help': {
                'keywords': ['help', 'support', 'assist', 'guide', 'how'],
                'answer': "🤖 **How I Can Help You**\n\n**📋 Order Products:**\n• Say 'place order' or 'order chicken'\n• I'll find available shops and guide you\n\n**🔍 Find Shops:**\n• Say 'find shops' or 'shops in 600001'\n• Get shop details and locations\n\n**📦 Track Orders:**\n• Say 'track order' or 'order status'\n• Check your order progress\n\n**🎫 Report Issues:**\n• Say 'I have a problem' or 'complaint'\n• File support tickets for any issues\n\n**❓ Get Answers:**\n• Ask about payment, timing, cancellation\n• Get instant answers to common questions\n\n**What would you like to do?**"
            },
            'how_to_order': {
                'keywords': ['how to order', 'ordering guide', 'how do i order', 'ordering process', 'step by step'],
                'answer': "🛒 **How to Place an Order - Step by Step**\n\n**Step 1:** Say 'place order' or 'order [product name]'\n**Step 2:** Tell me what product you want (e.g., 'chicken', 'rice', 'milk')\n**Step 3:** I'll show you available shops near you\n**Step 4:** Choose your preferred shop\n**Step 5:** Select products and quantities\n**Step 6:** Choose pickup time\n**Step 7:** Confirm your order\n\n**💡 Tips for Best Experience:**\n• Be specific with product names\n• Check shop timings before ordering\n• Confirm your address in profile\n• Have payment ready for pickup\n\n**Ready to start? Just say 'place order'!**"
            }
        }
        
        # Order flow states
        self.ORDER_STATES = {
            'ASKING_PRODUCT': 'asking_product',
            'SHOWING_SHOPS': 'showing_shops', 
            'ASKING_PICKUP_TIME': 'asking_pickup_time',
            'CONFIRMING_ORDER': 'confirming_order',
            'COMPLETE': 'complete'
        }
        
        # Shop finder states
        self.SHOP_STATES = {
            'ASKING_CRITERIA': 'asking_criteria',
            'SHOWING_RESULTS': 'showing_results'
        }

        # Complaint keywords for automatic detection
        self.complaint_keywords = [
            'complaint', 'complain', 'issue', 'problem', 'trouble', 'error', 'wrong', 
            'bad', 'terrible', 'awful', 'disappointed', 'unsatisfied', 'unhappy',
            'defective', 'damaged', 'spoiled', 'rotten', 'late', 'delay', 'missing',
            'incorrect', 'poor', 'quality', 'service', 'report', 'feedback'
        ]
        
        # Complaint status keywords
        self.complaint_status_keywords = [
            'ticket', 'my complaints', 'complaint status', 'support tickets',
            'ticket status', 'my tickets', 'complaint history', 'support history'
        ]

    def process_message(self, message: str, user_id: int = None, conversation_context: Dict = None) -> Dict[str, Any]:
        """Main message processing with comprehensive AI chat features"""
         # Explicit import to ensure availability
        try:
            # Initialize or update conversation context
            if conversation_context is None:
                conversation_context = {}
            
            # Store message in context
            if 'messages' not in conversation_context:
                conversation_context['messages'] = []
            
            conversation_context['messages'].append({
                'user': message,
                'timestamp': time.time()
            })
            
            # Keep only last 10 messages for context
            if len(conversation_context['messages']) > 10:
                conversation_context['messages'] = conversation_context['messages'][-10:]
            
            message_lower = message.lower().strip()
            
            # Handle active flows first
            if conversation_context.get('flow_type') == 'order':
                return self.handle_order_flow(message, user_id, conversation_context)
            elif conversation_context.get('flow_type') == 'shop_finder':
                return self.handle_shop_finder_flow(message, user_id, conversation_context)
            elif conversation_context.get('flow_type') == 'order_tracking':
                return self.handle_order_tracking_flow(message, user_id, conversation_context)
            
            # Intent classification for new conversations
            intent = self.classify_intent(message)
            
            # Route to appropriate handlers
            if intent == 'place_order':
                return self.start_order_flow(message, user_id, conversation_context)
            elif intent == 'find_shops':
                return self.start_shop_finder_flow(message, user_id, conversation_context)
            elif intent == 'track_order':
                return self.start_order_tracking_flow(message, user_id, conversation_context)
            elif intent == 'faq':
                return self.handle_faq_query(message, conversation_context)
            elif intent == 'contact':
                return self.handle_contact_query(conversation_context)
            elif intent == 'complaint':
                return self.start_complaint_flow(message, user_id, conversation_context)
            elif intent == 'complaint_status':
                return self.handle_complaint_status(message, user_id, conversation_context)
            elif intent == 'greeting':
                return self.handle_greeting(conversation_context)
            else:
                return self.handle_general_query(message, conversation_context)
        except Exception as e:
            print(f"Error in process_message: {e}")
            return {
                "success": False,
                "message": "❌ I'm having trouble understanding. Could you please try again?",
                "conversation_context": conversation_context
            }

    def classify_intent(self, message: str) -> str:
        """Classify user intent from message including menu numbers with text processing"""
        # Preprocess message: normalize case, fix common typos
        processed_message = self.preprocess_message(message)
        original_lower = message.lower().strip()
        
        # Handle menu numbers first
        if processed_message.strip() == '1':
            return 'place_order'
        elif processed_message.strip() == '2':
            return 'find_shops'
        elif processed_message.strip() == '3':
            return 'track_order'
        elif processed_message.strip() == '4':
            return 'faq'
        elif processed_message.strip() == '5':
            return 'contact'
        
        # Check for exact command phrases first (case insensitive) - HIGH PRIORITY
        if any(phrase in original_lower for phrase in ['find shops', 'find shop', 'shops near me', 'find stores', 'locate shops']):
            return 'find_shops'
        
        if any(phrase in original_lower for phrase in ['place order', 'place an order', 'make order']):
            return 'place_order'
        
        if any(phrase in original_lower for phrase in ['track order', 'track my order', 'order tracking', 'my orders', 'order status']):
            return 'track_order'
        
        # Check for complaint status inquiry BEFORE general complaint
        if any(keyword in processed_message for keyword in self.complaint_status_keywords) or re.search(r'ticket\s*#?\d+', processed_message):
            return 'complaint_status'
        
        # Check for complaint intent
        if any(keyword in processed_message for keyword in self.complaint_keywords):
            return 'complaint'
        
        # Check for "I want to find" patterns - these are shop search intents
        if re.search(r'i\s+want\s+to\s+find|i\s+need\s+to\s+find|looking\s+for\s+shops|want\s+shops|need\s+shops', original_lower):
            return 'find_shops'
        
        # Check for pincode pattern (6 digits) - this indicates shop search
        pincode_pattern = r'\b\d{6}\b'
        if re.search(pincode_pattern, processed_message):
            return 'find_shops'
        
        # Check for "shops in" pattern
        if 'shops in' in processed_message:
            return 'find_shops'
        
        if 'help' in original_lower:
            return 'faq'
        
        # Check for product names that indicate order intent - Comprehensive grocery list
        product_keywords = [
            # Basic food items
            'chicken', 'rice', 'milk', 'bread', 'vegetables', 'fruits', 'meat', 'fish', 'oil', 'wheat', 'sugar', 'salt', 
            'onion', 'potato', 'tomato', 'eggs', 'cheese', 'butter', 'yogurt', 'tea', 'coffee',
            
            # Personal care & hygiene
            'toothbrush', 'tooth brush', 'toothpaste', 'tooth paste', 'soap', 'shampoo', 'conditioner', 
            'body wash', 'face wash', 'moisturizer', 'deodorant', 'perfume', 'sanitary pads', 'tissues',
            'toilet paper', 'razor', 'shaving cream', 'hair oil', 'face cream', 'sunscreen', 'lotion',
            
            # Household items
            'detergent', 'washing powder', 'dish soap', 'floor cleaner', 'glass cleaner', 'toilet cleaner',
            'air freshener', 'phenyl', 'bleach', 'fabric softener', 'dish wash', 'liquid soap',
            
            # Spices & condiments
            'turmeric', 'chili powder', 'coriander', 'cumin', 'garam masala', 'black pepper', 'mustard seeds',
            'fennel seeds', 'cardamom', 'cinnamon', 'cloves', 'bay leaves', 'ginger', 'garlic', 'curry leaves',
            'mint leaves', 'coriander leaves', 'green chili', 'red chili', 'tamarind', 'coconut',
            
            # Vegetables
            'cabbage', 'cauliflower', 'brinjal', 'eggplant', 'okra', 'ladyfinger', 'beans', 'peas', 'carrot',
            'beetroot', 'radish', 'cucumber', 'bottle gourd', 'bitter gourd', 'pumpkin', 'drumstick',
            'spinach', 'fenugreek leaves', 'amaranth', 'lettuce', 'capsicum', 'bell pepper',
            
            # Fruits
            'apple', 'banana', 'orange', 'mango', 'grapes', 'pomegranate', 'watermelon', 'papaya',
            'pineapple', 'guava', 'lemon', 'lime', 'coconut', 'dates', 'figs', 'raisins', 'almonds',
            'cashews', 'walnuts', 'pistachios',
            
            # Dairy products
            'paneer', 'curd', 'buttermilk', 'cream', 'ghee', 'ice cream', 'cottage cheese','Milk','milk'
            
            # Grains & pulses
            'wheat flour', 'rice flour', 'gram flour', 'corn flour', 'oats', 'quinoa', 'barley',
            'lentils', 'dal', 'moong dal', 'toor dal', 'chana dal', 'urad dal', 'masoor dal',
            'rajma', 'chickpeas', 'black gram', 'green gram','Rice flour',
            
            # Beverages
            'soft drink', 'juice', 'energy drink', 'water bottle', 'coconut water', 'lassi',
            'cold drink', 'soda', 'beer', 'wine', 'whisky', 'rum', 'vodka',
            
            # Snacks & packaged foods
            'biscuits', 'cookies', 'chips', 'namkeen', 'mixture', 'noodles', 'pasta', 'sauce',
            'ketchup', 'jam', 'honey', 'peanut butter', 'pickle', 'papad', 'ready to eat','Biscuits',
            
            # Baby care
            'baby food', 'baby oil', 'baby powder', 'diapers', 'baby soap', 'baby shampoo',
            'feeding bottle', 'baby wipes',
            
            # Kitchen essentials
            'aluminum foil', 'plastic wrap', 'garbage bags', 'storage containers', 'lunch box',
            'water bottle', 'thermos', 'kitchen towel', 'napkins', 'paper plates', 'plastic spoons',
            
            # Medical/health
            'medicine', 'tablet', 'syrup', 'ointment', 'bandage', 'cotton', 'antiseptic',
            'thermometer', 'mask', 'sanitizer', 'hand wash', 'vitamins', 'protein powder',
            
            # Electronics/batteries
            'battery', 'batteries', 'charger', 'earphones', 'mobile cover', 'screen guard',
            
            # Stationery
            'pen', 'pencil', 'notebook', 'paper', 'eraser', 'sharpener', 'stapler', 'glue',
            
            # Pet care
            'pet food', 'dog food', 'cat food', 'bird food', 'fish food',
            
            # Cleaning supplies
            'broom', 'mop', 'bucket', 'scrubber', 'sponge', 'rubber gloves', 'dustpan'
        ]
        
        if any(product in original_lower for product in product_keywords):
            # If they mention a product, it's likely an order intent
            return 'place_order'
        
        # Order keywords - enhanced
        order_keywords = ['buy', 'purchase', 'want', 'need', 'get', 'order', 'i want to order', 'make order']
        
        # Shop finder keywords - check both original and processed message
        shop_keywords = ['shop', 'store', 'where', 'location', 'find']
        
        # Order tracking keywords - enhanced
        track_keywords = ['track', 'status', 'check order']
        
        # Greeting keywords
        greeting_keywords = ['hello', 'hi', 'hey', 'good morning', 'good evening', 'start', 'begin', 'menu', 'main menu']
        
        # FAQ keywords
        faq_keywords = ['how', 'what', 'when', 'payment', 'timing', 'cancel']
        
        # Contact keywords
        contact_keywords = ['contact', 'phone', 'email', 'support', 'call']
        
        # Check for order tracking
        if any(keyword in processed_message for keyword in track_keywords):
            return 'track_order'
        
        # Check for order intent
        if any(keyword in processed_message for keyword in order_keywords):
            return 'place_order'
        
        # Check for shop finder intent - check both processed and original
        if any(keyword in processed_message for keyword in shop_keywords) or any(keyword in original_lower for keyword in shop_keywords):
            return 'find_shops'
        
        # Check for contact
        if any(keyword in processed_message for keyword in contact_keywords):
            return 'contact'
        
        # Check for greetings
        if any(keyword in processed_message for keyword in greeting_keywords):
            return 'greeting'
        
        # Check for FAQ
        if any(keyword in processed_message for keyword in faq_keywords):
            return 'faq'
        
        return 'general'

    def handle_greeting(self, conversation_context: Dict) -> Dict[str, Any]:
        """Handle greeting messages with menu options"""
        menu_message = """👋 **Welcome to Time2Order AI Assistant!**

🎯 **Quick Menu - Type any number or keyword:**

**1️⃣ Place Order** - `1` or `place order`
   Order products from local shops

**2️⃣ Find Shops** - `2` or `find shops` 
   Discover shops near you

**3️⃣ Track Order** - `3` or `track order`
   Check your order status

**4️⃣ FAQ & Help** - `4` or `help`
   Get answers to common questions

**5️⃣ Contact Support** - `5` or `contact`
   Get contact information

---
💬 **Or just type naturally!** Examples:
• "I need chicken from nearby shops"
• "What shops are in 600001?"
• "How do I cancel my order?"

**What can I help you with today?**"""

        return {
            "success": True,
            "message": menu_message,
            "conversation_context": conversation_context,
            "quick_actions": [
                {"text": "1️⃣ Place Order", "message": "place order"},
                {"text": "2️⃣ Find Shops", "message": "find shops"},
                {"text": "3️⃣ Track Order", "message": "track order"},
                {"text": "4️⃣ FAQ & Help", "message": "help"},
                {"text": "5️⃣ Contact Support", "message": "contact"}
            ]
        }

    def start_order_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Start the order placement flow"""
        # Check if user is logged in
        if not user_id:
            return {
                "success": False,
                "message": "🔐 **Please log in to place orders!**\n\nYou need to be logged in to place orders. After logging in, just say 'place order' and I'll help you!",
                "conversation_context": conversation_context
            }
        
        # Try to extract product from initial message
        product_name = self.extract_product_name(message)
        
        if product_name:
            # User mentioned a product, search for it
            return self.search_product_for_order(product_name, user_id, conversation_context)
        else:
            # Ask what product they want
            conversation_context.update({
                'flow_type': 'order',
                'state': self.ORDER_STATES['ASKING_PRODUCT'],
                'user_id': user_id
            })
            
            return {
                "success": True,
                "message": """🛒 **Let's place your order!**

**What product(s) would you like to order?**

**Single Product Examples:**
• "I want chicken" • "Need milk" • "Rice" • "Toothbrush"

**Multiple Products Examples:**
• "I want chicken and rice"
• "Need milk, bread, and eggs"
• "Toothbrush, toothpaste, soap"

**Popular Categories:**
🍖 **Food:** Chicken, Rice, Milk, Bread, Eggs, Oil, Vegetables, Fruits
🧴 **Personal Care:** Toothbrush, Toothpaste, Soap, Shampoo, Deodorant
🏠 **Household:** Detergent, Dish soap, Tissues, Toilet paper
🌶️ **Spices:** Turmeric, Chili powder, Garam masala, Salt, Sugar
🥤 **Beverages:** Tea, Coffee, Juice, Soft drinks

**💡 Tips:**
• You can order multiple products from the same shop
• We'll find shops in your area that have your items
• Products must be available in the same shop for one order

**Type the product name(s) below:**""",
                "type": "order_start",
                "conversation_context": conversation_context
            }

    def handle_order_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Handle order flow based on current state"""
        current_state = conversation_context.get('state')
        
        if current_state == self.ORDER_STATES['ASKING_PRODUCT']:
            product_name = self.extract_product_name(message)
            if product_name:
                return self.search_product_for_order(product_name, user_id, conversation_context)
            else:
                return {
                    "success": False,
                    "message": "❓ **I couldn't identify the product(s).**\n\n**Please specify what you'd like to order:**\n\n**Food Items:**\n• Chicken • Milk • Rice • Bread • Vegetables • Eggs\n\n**Personal Care:**\n• Toothbrush • Toothpaste • Soap • Shampoo\n\n**Household Items:**\n• Detergent • Dish soap • Tissues • Toilet paper\n\n**Multiple Products:**\n• \"Chicken and rice\"\n• \"Toothbrush, toothpaste, soap\"\n• \"Milk, bread, eggs\"\n\n**What product(s) do you want?**",
                    "conversation_context": conversation_context
                }
        
        elif current_state == self.ORDER_STATES['SHOWING_SHOPS']:
            return self.handle_shop_selection(message, conversation_context)
        
        elif current_state == self.ORDER_STATES['ASKING_PICKUP_TIME']:
            return self.handle_pickup_time(message, conversation_context)
        
        elif current_state == self.ORDER_STATES['CONFIRMING_ORDER']:
            return self.handle_order_confirmation(message, conversation_context)
        
        else:
            return self.start_order_flow(message, user_id, conversation_context)

    def search_product_for_order(self, product_name: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Search for product across shops - enhanced for multiple products"""
        try:
            # Get user's pincode for filtering
            user_pincode = self.get_user_pincode(user_id)
            print(f"User {user_id} pincode: {user_pincode}")
            
            if not user_pincode or user_pincode == '632009':  # Default fallback pincode
                return {
                    "success": False,
                    "message": "❌ **Please update your address in your profile**\n\nTo place orders, we need your pincode to find nearby shops.\n\n**Please:**\n1. Visit your profile page\n2. Update your pincode\n3. Try ordering again\n\n**Or try 'find shops' to see all available areas**",
                    "conversation_context": conversation_context
                }
            
            # Search for shops with this product - ONLY in user's pincode
            shops_with_products = self.find_shops_with_product(product_name, user_pincode)
            
            if not shops_with_products:
                # Handle multiple products case
                if ',' in product_name:
                    product_list = [p.strip() for p in product_name.split(',')]
                    return {
                        "success": False,
                        "message": f"❌ **No shops found with {', '.join(product_list)} in your area ({user_pincode})**\n\n**Try these alternatives:**\n• Search for one product at a time\n• Check available shops: 'find shops'\n• Try different product names\n\n**Available areas:** You can only order from shops in your pincode ({user_pincode}).\n\n**What else can I help you with?**",
                        "conversation_context": conversation_context
                    }
                else:
                    return {
                        "success": False,
                        "message": f"❌ **No shops found with '{product_name}' in your area ({user_pincode})**\n\n**Try these alternatives:**\n• Check spelling: 'chicken', 'milk', 'rice'\n• Find all shops: 'find shops'\n• Try similar products\n\n**Note:** We only show shops from your pincode ({user_pincode}) for convenient pickup.\n\n**What else would you like to order?**",
                        "conversation_context": conversation_context
                    }
            
            # Update conversation context
            conversation_context.update({
                'flow_type': 'order',
                'state': self.ORDER_STATES['SHOWING_SHOPS'],
                'product_name': product_name,
                'shops_with_products': shops_with_products,
                'user_id': user_id,
                'user_pincode': user_pincode
            })
            
            # Create shop selection message
            product_display = product_name if ',' not in product_name else f"products ({product_name})"
            message = f"✅ **Found {len(shops_with_products)} shops with {product_display} in {user_pincode}:**\n\n"
            
            for i, shop_data in enumerate(shops_with_products[:5], 1):
                shop = shop_data['shop']
                products = shop_data['products']
                
                # Get price range for display
                if products:
                    prices = [p['product_price'] for p in products]
                    min_price = min(prices)
                    max_price = max(prices)
                    if min_price == max_price:
                        price_info = f"₹{min_price}"
                    else:
                        price_info = f"₹{min_price} - ₹{max_price}"
                else:
                    price_info = "Price varies"
                
                message += f"**{i}. {shop['shop_name']}**\n"
                message += f"   📍 {shop['shop_address']}, {shop['pincode']}\n"
                message += f"   📞 {shop.get('mobile_number', 'N/A')}\n"
                message += f"   💰 {price_info} ({len(products)} products available)\n"
                message += f"   🟢 {shop.get('shop_status', 'Unknown')}\n\n"
            
            if len(shops_with_products) > 5:
                message += f"*... and {len(shops_with_products) - 5} more shops in your area*\n\n"
            
            message += "**Reply with shop number (1, 2, 3...) to select your preferred shop!**"
            
            return {
                "success": True,
                "message": message,
                "type": "shop_selection",
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in search_product_for_order: {e}")
            return {
                "success": False,
                "message": "❌ Error searching for products. Please try again.",
                "conversation_context": conversation_context
            }

    def handle_shop_selection(self, message: str, conversation_context: Dict) -> Dict[str, Any]:
        """Handle shop selection from user"""
        try:
            # Extract shop number
            
            match = re.search(r'\b(\d+)\b', message.strip())
            if not match:
                return {
                    "success": False,
                    "message": "❓ **Please select a shop by number**\n\nReply with the shop number (1, 2, 3...) to continue with your order.",
                    "conversation_context": conversation_context
                }
            
            shop_index = int(match.group(1)) - 1
            shops_with_products = conversation_context.get('shops_with_products', [])
            
            if shop_index < 0 or shop_index >= len(shops_with_products):
                return {
                    "success": False,
                    "message": f"❌ **Invalid selection**\n\nPlease choose a number between 1 and {len(shops_with_products)}.",
                    "conversation_context": conversation_context
                }
            
            selected_shop_data = shops_with_products[shop_index]
            
            # Update conversation context
            conversation_context.update({
                'state': self.ORDER_STATES['ASKING_PICKUP_TIME'],
                'selected_shop': selected_shop_data
            })
            
            shop = selected_shop_data['shop']
            products = selected_shop_data['products']
            
            message = f"✅ **Great choice! You selected:**\n\n"
            message += f"🏪 **{shop['shop_name']}**\n"
            message += f"📍 {shop['shop_address']}, {shop['pincode']}\n"
            message += f"📞 {shop['mobile_number']}\n\n"
            
            message += f"📦 **Available '{conversation_context['product_name']}':**\n"
            for product in products[:3]:
                message += f"• {product['product_name']} - ₹{product['product_price']}\n"
            
            message += "\n⏰ **When would you like to pick up your order?**\n\n"
            message += "**Examples:**\n"
            message += "• Tomorrow 2pm\n"
            message += "• Today 6pm\n"
            message += "• Monday 10am\n\n"
            message += "**Please specify your preferred pickup time:**"
            
            return {
                "success": True,
                "message": message,
                "type": "pickup_time",
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in handle_shop_selection: {e}")
            return {
                "success": False,
                "message": "❌ Error processing shop selection. Please try again.",
                "conversation_context": conversation_context
            }

    def handle_pickup_time(self, message: str, conversation_context: Dict) -> Dict[str, Any]:
        """Handle pickup time selection"""
        try:
            pickup_time = self.parse_pickup_time(message)
            
            if not pickup_time:
                return {
                    "success": False,
                    "message": "❓ **Please specify a valid pickup time**\n\n**Examples:**\n• Tomorrow 2pm\n• Today 6pm\n• Monday 10am\n• 2024-07-15 14:30\n\n**When would you like to pick up your order?**",
                    "conversation_context": conversation_context
                }
            
            # Check if pickup time is in the future
            if pickup_time <= datetime.now():
                return {
                    "success": False,
                    "message": "⏰ **Pickup time must be in the future**\n\nPlease choose a time after now. What time would you like to pick up your order?",
                    "conversation_context": conversation_context
                }
            
            # Update conversation context
            conversation_context.update({
                'state': self.ORDER_STATES['CONFIRMING_ORDER'],
                'pickup_time': pickup_time.isoformat(),
                'pickup_time_formatted': pickup_time.strftime('%A, %B %d, %Y at %I:%M %p')
            })
            
            # Create order confirmation
            shop_data = conversation_context['selected_shop']
            shop = shop_data['shop']
            products = shop_data['products']
            
            message = "📋 **Order Confirmation**\n\n"
            message += f"🏪 **Shop:** {shop['shop_name']}\n"
            message += f"📍 **Address:** {shop['shop_address']}, {shop['pincode']}\n"
            message += f"📞 **Phone:** {shop['mobile_number']}\n\n"
            
            message += f"📦 **Product:** {conversation_context['product_name']}\n"
            if products:
                first_product = products[0]
                message += f"💰 **Price:** ₹{first_product['product_price']}\n"
            
            message += f"⏰ **Pickup Time:** {conversation_context['pickup_time_formatted']}\n\n"
            
            message += "**Is this correct?**\n\n"
            message += "✅ Reply **'YES'** or **'CONFIRM'** to place order\n"
            message += "❌ Reply **'NO'** or **'CANCEL'** to cancel"
            
            return {
                "success": True,
                "message": message,
                "type": "order_confirmation",
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in handle_pickup_time: {e}")
            return {
                "success": False,
                "message": "❌ Error processing pickup time. Please try again.",
                "conversation_context": conversation_context
            }

    def handle_order_confirmation(self, message: str, conversation_context: Dict) -> Dict[str, Any]:
        """Handle final order confirmation"""
        try:
            message_lower = message.lower().strip()
            
            # Check for confirmation
            if any(word in message_lower for word in ['yes', 'confirm', 'ok', 'place', 'proceed']):
                # Place the order
                return self.place_final_order(conversation_context)
            
            # Check for cancellation
            elif any(word in message_lower for word in ['no', 'cancel', 'stop', 'abort']):
                # Reset conversation context
                conversation_context.clear()
                
                return {
                    "success": True,
                    "message": "❌ **Order Cancelled**\n\nNo problem! Your order has been cancelled.\n\n**What would you like to do next?**\n• Place a new order\n• Find shops\n• Track existing orders\n\n**How can I help you?**",
                    "type": "order_cancelled",
                    "conversation_context": conversation_context
                }
            
            else:
                return {
                    "success": False,
                    "message": "❓ **Please confirm your order:**\n\n✅ Reply **'YES'** to place the order\n❌ Reply **'NO'** to cancel\n\n**What would you like to do?**",
                    "conversation_context": conversation_context
                }
                
        except Exception as e:
            print(f"Error in handle_order_confirmation: {e}")
            return {
                "success": False,
                "message": "❌ Error processing confirmation. Please try again.",
                "conversation_context": conversation_context
            }

    def place_final_order(self, conversation_context: Dict) -> Dict[str, Any]:
        """Place the final order in database"""
        try:
            # Validate required data
            if 'selected_shop' not in conversation_context:
                return {
                    "success": False,
                    "message": "❌ **Session expired.** Please start a new order by saying 'place order'.",
                    "conversation_context": {}
                }
            
            shop_data = conversation_context['selected_shop']
            shop = shop_data['shop']
            products = shop_data['products']
            pickup_time = conversation_context.get('pickup_time')
            user_id = conversation_context.get('user_id')
            
            # Validate user login
            if not user_id:
                return {
                    "success": False,
                    "message": "❌ **Please log in first.** You need to be logged in to place orders.\n\n**Visit our website to create an account and then try ordering again.**",
                    "conversation_context": {}
                }
            
            # Get the first available product for the order
            if not products:
                return {
                    "success": False,
                    "message": "❌ **Product not available.** Please choose a different shop or product.\n\n**Type 'place order' to start over.**",
                    "conversation_context": {}
                }
            
            selected_product = products[0]  # Take first product
            
            # Validate pickup time
            if not pickup_time:
                return {
                    "success": False,
                    "message": "❌ **Pickup time missing.** Please start over by saying 'place order'.",
                    "conversation_context": {}
                }
            
            # Create order in database
            order_id = self.create_order_in_database(
                user_id=user_id,
                shop_id=shop['id'],
                product_id=selected_product['id'],
                pickup_time=pickup_time,
                total_amount=float(selected_product['product_price'])
            )
            
            if order_id:
                # Send email notifications
                email_sent = self.send_order_confirmation_emails(
                    order_id=order_id,
                    user_id=user_id,
                    shop=shop,
                    product=selected_product,
                    pickup_time=pickup_time
                )
                
                # Clear conversation context
                old_context = conversation_context.copy()
                conversation_context.clear()
                
                # Send success message
                message = "🎉 **Order Placed Successfully!**\n\n"
                message += f"🎫 **Order ID:** #{order_id}\n"
                message += f"🏪 **Shop:** {shop['shop_name']}\n"
                message += f"📦 **Product:** {selected_product['product_name']}\n"
                message += f"💰 **Amount:** ₹{selected_product['product_price']}\n"
                message += f"⏰ **Pickup:** {old_context.get('pickup_time_formatted', 'As scheduled')}\n\n"
                
                if email_sent:
                    message += "✅ **Order confirmation emails sent!**\n"
                else:
                    message += "✅ **Order confirmation sent!**\n"
                message += "📞 **Shop will contact you soon**\n\n"
                
                message += "**What's next?**\n"
                message += "• Track your order: 'track order'\n"
                message += "• Place another order: 'place order'\n"
                message += "• Find more shops: 'find shops'\n\n"
                
                message += "**Thank you for using Time2Order! 😊**"
                
                return {
                    "success": True,
                    "message": message,
                    "type": "order_success",
                    "order_id": order_id,
                    "notification_sound": "order_placed",
                    "conversation_context": conversation_context,
                    "quick_actions": [
                        {"text": "📦 Track Order", "message": "track order"},
                        {"text": "🛒 Place New Order", "message": "place order"},
                        {"text": "🔍 Find Shops", "message": "find shops"},
                        {"text": "🏠 Main Menu", "message": "menu"}
                    ]
                }
            else:
                return {
                    "success": False,
                    "message": "❌ **Order Failed**\n\n**Possible reasons:**\n• Database connection issue\n• Shop temporarily unavailable\n• Product out of stock\n\n**Please try again in a few moments or contact the shop directly.**\n\n**Shop Phone:** " + shop.get('mobile_number', 'Not available'),
                    "conversation_context": {},
                    "quick_actions": [
                        {"text": "🔄 Try Again", "message": "place order"},
                        {"text": "🔍 Find Other Shops", "message": "find shops"},
                        {"text": "📞 Contact Support", "message": "contact"},
                        {"text": "🏠 Main Menu", "message": "menu"}
                    ]
                }
                
        except Exception as e:
            print(f"Error in place_final_order: {e}")
            return {
                "success": False,
                "message": "❌ **System Error**\n\nSomething went wrong with our ordering system. Please try again in a few moments.\n\n**If the problem persists, please contact support.**",
                "conversation_context": {},
                "quick_actions": [
                    {"text": "🔄 Try Again", "message": "place order"},
                    {"text": "📞 Contact Support", "message": "contact"},
                    {"text": "🏠 Main Menu", "message": "menu"}
                ]
            }

    def start_shop_finder_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Start the shop finder flow"""
        # Try to extract pincode or shop name from message
        pincode = self.extract_pincode(message)
        shop_name = self.extract_shop_name(message)
        
        # Handle common shop search patterns
        message_lower = message.lower().strip()
        
        # If user says something like "I want to find shops near me" or similar
        if any(phrase in message_lower for phrase in ['near me', 'nearby', 'around me', 'close to me']) or \
           any(phrase in message_lower for phrase in ['i want to find', 'looking for shops', 'want shops']):
            # Try to get user's pincode if logged in
            if user_id:
                user_pincode = self.get_user_pincode(user_id)
                if user_pincode and user_pincode != '632009':  # If we have actual user pincode
                    return self.search_shops_by_pincode(user_pincode, conversation_context)
            
            # Ask for location
            conversation_context.update({
                'flow_type': 'shop_finder',
                'state': self.SHOP_STATES['ASKING_CRITERIA']
            })
            
            return {
                "success": True,
                "message": """🔍 **I'll help you find shops near you!**

**Please tell me your location:**

**By Pincode (Recommended):**
• Type: "638112" or "shops in 638112"

**Popular Areas:**
• 638112 - Erode
• 600001 - Chennai
• 400001 - Mumbai  
• 110001 - Delhi
• 560001 - Bangalore

**What's your pincode or preferred area?**""",
                "type": "shop_finder",
                "conversation_context": conversation_context,
                "quick_actions": [
                    {"text": "📍 My Area (638112)", "message": "638112"},
                    {"text": "🏙️ Chennai (600001)", "message": "600001"},
                    {"text": "🏙️ Mumbai (400001)", "message": "400001"},
                    {"text": "🏙️ Delhi (110001)", "message": "110001"}
                ]
            }
        
        if pincode:
            return self.search_shops_by_pincode(pincode, conversation_context)
        elif shop_name:
            return self.search_shops_by_name(shop_name, conversation_context)
        else:
            # Ask for search criteria
            conversation_context.update({
                'flow_type': 'shop_finder',
                'state': self.SHOP_STATES['ASKING_CRITERIA']
            })
            
            message = """🔍 **Let's find shops for you!**

**How would you like to search?**

**By Pincode:**
• Type: "638112" or "shops in 638112"

**By Shop Name:**
• Type: "Fresh Mart" or "shops named Green"

**Popular Pincodes:**
• 638112 - Erode
• 600001 - Chennai
• 400001 - Mumbai  
• 110001 - Delhi
• 560001 - Bangalore

**What's your preference?**"""

            return {
                "success": True,
                "message": message,
                "type": "shop_finder",
                "conversation_context": conversation_context,
                "quick_actions": [
                    {"text": "📍 By Pincode", "message": "search by pincode"},
                    {"text": "🏪 By Shop Name", "message": "search by shop name"},
                    {"text": "📍 Erode (638112)", "message": "638112"},
                    {"text": "🏙️ Chennai (600001)", "message": "600001"}
                ]
            }

    def handle_shop_finder_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Handle shop finder flow"""
        current_state = conversation_context.get('state')
        
        if current_state == self.SHOP_STATES['ASKING_CRITERIA']:
            # Try to extract search criteria
            pincode = self.extract_pincode(message)
            shop_name = self.extract_shop_name(message)
            
            if pincode:
                return self.search_shops_by_pincode(pincode, conversation_context)
            elif shop_name:
                return self.search_shops_by_name(shop_name, conversation_context)
            else:
                return {
                    "success": False,
                    "message": "❓ **Please specify how you'd like to search:**\n\n**Examples:**\n• Type a pincode: '600001'\n• Type shop name: 'Fresh Mart'\n• Say: 'shops in 400001'\n\n**What would you like to search for?**",
                    "conversation_context": conversation_context
                }
        else:
            # Default to starting shop finder
            return self.start_shop_finder_flow(message, user_id, conversation_context)

    def search_shops_by_pincode(self, pincode: str, conversation_context: Dict) -> Dict[str, Any]:
        """Search shops by pincode"""
        try:
            shops = self.db.get_shops_by_pincode(pincode)
            
            if not shops:
                return {
                    "success": False,
                    "message": f"❌ **No shops found in pincode {pincode}**\n\n**Try these alternatives:**\n• 600001 (Chennai)\n• 400001 (Mumbai)\n• 110001 (Delhi)\n• 560001 (Bangalore)\n\n**Want to search by shop name instead?**",
                    "conversation_context": conversation_context
                }
            
            # Clear flow type to end shop finder
            conversation_context.pop('flow_type', None)
            conversation_context.pop('state', None)
            
            message = f"✅ **Found {len(shops)} shops in {pincode}:**\n\n"
            
            for i, shop in enumerate(shops[:8], 1):
                message += f"**{i}. {shop['shop_name']}**\n"
                message += f"   📍 {shop['shop_address']}\n"
                message += f"   📞 {shop.get('mobile_number', 'N/A')}\n"
                message += f"   🏷️ {shop.get('category', 'General')}\n"
                message += f"   🟢 {shop.get('shop_status', 'Unknown')}\n"
                
                # Format map link as clickable HTML link
                if shop.get('map_link'):
                    map_url = shop['map_link']
                    if not map_url.startswith('http'):
                        map_url = 'https://' + map_url
                    message += f"   🗺️ <a href='{map_url}' target='_blank' rel='noopener'>View on Map</a>\n"
                
                message += "\n"
            
            if len(shops) > 8:
                message += f"*... and {len(shops) - 8} more shops*\n\n"
            
            message += "**Want to order from any shop? Just say 'place order'!**"
            
            return {
                "success": True,
                "message": message,
                "type": "shop_results",
                "shops_found": len(shops),
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in search_shops_by_pincode: {e}")
            return {
                "success": False,
                "message": "❌ Error searching shops. Please try again.",
                "conversation_context": conversation_context
            }

    def search_shops_by_name(self, shop_name: str, conversation_context: Dict) -> Dict[str, Any]:
        """Search shops by name"""
        try:
            shops = self.db.get_shops_by_name(shop_name)
            
            if not shops:
                return {
                    "success": False,
                    "message": f"❌ **No shops found with name '{shop_name}'**\n\n**Try these alternatives:**\n• Fresh Mart\n• Green Store\n• Daily Needs\n• Super Market\n\n**Want to search by pincode instead?**",
                    "conversation_context": conversation_context
                }
            
            # Clear flow type to end shop finder
            conversation_context.pop('flow_type', None)
            conversation_context.pop('state', None)
            
            message = f"✅ **Found {len(shops)} shops matching '{shop_name}':**\n\n"
            
            for i, shop in enumerate(shops[:8], 1):
                message += f"**{i}. {shop['shop_name']}**\n"
                message += f"   📍 {shop['shop_address']}, {shop['pincode']}\n"
                message += f"   📞 {shop.get('mobile_number', 'N/A')}\n"
                message += f"   🏷️ {shop.get('category', 'General')}\n"
                message += f"   🟢 {shop.get('shop_status', 'Unknown')}\n\n"
            
            if len(shops) > 8:
                message += f"*... and {len(shops) - 8} more shops*\n\n"
            
            message += "**Want to order from any shop? Just say 'place order'!**"
            
            return {
                "success": True,
                "message": message,
                "type": "shop_results",
                "shops_found": len(shops),
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in search_shops_by_name: {e}")
            return {
                "success": False,
                "message": "❌ Error searching shops. Please try again.",
                "conversation_context": conversation_context
            }

    def start_order_tracking_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Start order tracking flow"""
        if not user_id:
            return {
                "success": False,
                "message": "🔐 **Please log in to track orders!**\n\nYou need to be logged in to track your orders.",
                "conversation_context": conversation_context
            }
        
        # Try to extract order ID from message
        order_id = self.extract_order_id(message)
        
        if order_id:
            return self.get_order_status(order_id, user_id, conversation_context)
        else:
            # Show all user orders
            return self.get_user_orders(user_id, conversation_context)

    def handle_order_tracking_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Handle order tracking flow"""
        order_id = self.extract_order_id(message)
        
        if order_id:
            return self.get_order_status(order_id, user_id, conversation_context)
        else:
            return {
                "success": False,
                "message": "❓ **Please provide order ID**\n\nExample: 'track order 123' or just '123'\n\n**Which order would you like to track?**",
                "conversation_context": conversation_context
            }

    def get_order_status(self, order_id: int, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Get order status"""
        try:
            # Clear tracking flow
            conversation_context.pop('flow_type', None)
            conversation_context.pop('state', None)
            
            order = self.db.get_order_by_id(order_id, user_id)
            
            if not order:
                return {
                    "success": False,
                    "message": f"❌ **Order #{order_id} not found**\n\nPlease check the order ID or view all your orders by saying 'my orders'.",
                    "conversation_context": conversation_context
                }
            
            message = f"📦 **Order #{order_id} Status**\n\n"
            message += f"🏪 **Shop:** {order.get('shop_name', 'Unknown')}\n"
            message += f"📅 **Order Date:** {order.get('order_date', 'Unknown')}\n"
            message += f"⏰ **Pickup Time:** {order.get('picking_time', 'Unknown')}\n"
            message += f"💰 **Amount:** ₹{order.get('total_amount', '0')}\n"
            message += f"📋 **Status:** {order.get('status', 'Unknown').title()}\n\n"
            
            if order.get('shop_phone'):
                message += f"📞 **Shop Contact:** {order['shop_phone']}\n\n"
            
            # Status-specific messages and notification sounds
            status = order.get('status', '').lower()
            notification_sound = None
            
            if status == 'pending':
                message += "⏳ **Your order is being prepared**\n"
                message += "The shop will contact you soon with updates."
            elif status == 'ready':
                message += "✅ **Your order is ready for pickup!**\n"
                message += "Please visit the shop to collect your order."
                notification_sound = "order_ready"  # Special sound for pickup ready
            elif status == 'completed':
                message += "🎉 **Order completed successfully!**\n"
                message += "Thank you for using Time2Order!"
                notification_sound = "order_completed"  # Sound for order completed
            elif status == 'confirmed':
                message += "✅ **Order confirmed by shop**\n"
                message += "Your order is being prepared."
                notification_sound = "order_updated"  # Sound for confirmation
            elif status == 'preparing':
                message += "👨‍🍳 **Order is being prepared**\n"
                message += "Estimated time: Check with shop for updates."
                notification_sound = "order_updated"  # Sound for preparation update
            elif status == 'cancelled':
                message += "❌ **Order has been cancelled**\n"
                message += "Please contact the shop for more details."
                notification_sound = "order_updated"  # Sound for cancellation
            else:
                message += "📞 **Contact the shop for more details**"
            
            response = {
                "success": True,
                "message": message,
                "type": "order_status",
                "conversation_context": conversation_context
            }
            
            # Add notification sound if status indicates an update
            if notification_sound:
                response["notification_sound"] = notification_sound
            
            # Add order data for notification system
            response["order"] = {
                "order_id": order.get('order_id'),
                "status": order.get('status', '').lower(),
                "shop_name": order.get('shop_name', ''),
                "order_date": order.get('order_date', ''),
                "total_amount": order.get('total_amount', 0)
            }
                
            return response
            
        except Exception as e:
            print(f"Error in get_order_status: {e}")
            return {
                "success": False,
                "message": "❌ Error getting order status. Please try again.",
                "conversation_context": conversation_context
            }

    def get_user_orders(self, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Get all user orders"""
        try:
            # Clear tracking flow
            conversation_context.pop('flow_type', None)
            conversation_context.pop('state', None)
            
            orders = self.db.get_user_orders(user_id)
            
            if not orders:
                return {
                    "success": True,
                    "message": "📦 **No orders found**\n\nYou haven't placed any orders yet.\n\n**Ready to place your first order? Just say 'place order'!**",
                    "conversation_context": conversation_context
                }
            
            message = f"📦 **Your Orders ({len(orders)} total):**\n\n"
            
            # Show last 5 orders
            for order in orders[:5]:
                message += f"**Order #{order.get('order_id', 'N/A')}**\n"
                message += f"🏪 {order.get('shop_name', 'Unknown Shop')}\n"
                message += f"📅 {order.get('order_date', 'Unknown Date')}\n"
                message += f"💰 ₹{order.get('total_amount', '0')}\n"
                message += f"📋 {order.get('status', 'Unknown').title()}\n\n"
            
            if len(orders) > 5:
                message += f"*... and {len(orders) - 5} more orders*\n\n"
            
            message += "**To track a specific order, say 'track order 123' (replace 123 with order ID)**"
            
            return {
                "success": True,
                "message": message,
                "type": "user_orders",
                "conversation_context": conversation_context
            }
            
        except Exception as e:
            print(f"Error in get_user_orders: {e}")
            return {
                "success": False,
                "message": "❌ Error getting orders. Please try again.",
                "conversation_context": conversation_context
            }

    def handle_faq_query(self, message: str, conversation_context: Dict) -> Dict[str, Any]:
        """Handle FAQ queries with menu system"""
        message_lower = message.lower()
        
        # If user just said "help" or "faq", show the menu
        if message_lower.strip() in ['help', 'faq', 'questions', '4']:
            faq_menu = """❓ **Frequently Asked Questions - Choose a topic:**

**� A. Order Management** - Type `A` or `order`
• How to place orders
• Order modification and cancellation
• Pickup scheduling

**💳 B. Payment Methods** - Type `B` or `payment`
• Accepted payment methods
• When to pay for orders

**🕒 C. Service Hours** - Type `C` or `timing`
• Shop timings and availability
• Order placement hours

**❌ D. Order Cancellation** - Type `D` or `cancel`
• How to cancel orders
• Refund policies

**🛒 E. How to Order** - Type `E` or `how to order`
• Step-by-step ordering guide
• Tips for best experience

**📞 F. Contact Support** - Type `F` or `contact`
• Get help from real humans
• Emergency support options

---
💬 **Or ask directly:** "How do I pay?" or "What are pickup hours?"

**What would you like to know about?**"""

            return {
                "success": True,
                "message": faq_menu,
                "type": "faq_menu",
                "conversation_context": conversation_context,
                "quick_actions": [
                    {"text": "� Order Info", "message": "order"},
                    {"text": "💳 Payment Methods", "message": "payment"},
                    {"text": "🕒 Service Hours", "message": "timing"},
                    {"text": "❌ Cancellation", "message": "cancel"},
                    {"text": "🛒 How to Order", "message": "how to order"},
                    {"text": "📞 Contact Support", "message": "contact"}
                ]
            }
        
        # Handle FAQ menu selections
        if message_lower.strip() == 'a':
            message_lower = 'order'
        elif message_lower.strip() == 'b':
            message_lower = 'payment'
        elif message_lower.strip() == 'c':
            message_lower = 'timing'
        elif message_lower.strip() == 'd':
            message_lower = 'cancel'
        elif message_lower.strip() == 'e':
            message_lower = 'how to order'
        elif message_lower.strip() == 'f':
            message_lower = 'contact'
        
        # Check each FAQ category
        for category, faq_data in self.faq_database.items():
            keywords = faq_data['keywords']
            if any(keyword in message_lower for keyword in keywords):
                response_message = faq_data['answer'] + "\n\n**Need more help? Type `help` for main FAQ menu or ask another question!**"
                return {
                    "success": True,
                    "message": response_message,
                    "type": "faq",
                    "category": category,
                    "conversation_context": conversation_context,
                    "quick_actions": [
                        {"text": "❓ More Questions", "message": "help"},
                        {"text": "🏠 Main Menu", "message": "menu"},
                        {"text": "🛒 Place Order", "message": "place order"},
                        {"text": "📞 Contact Support", "message": "contact"}
                    ]
                }
        
        # Default FAQ response for unmatched queries
        return {
            "success": True,
            "message": self.faq_database['help']['answer'] + "\n\n**Type `help` to see all FAQ topics!**",
            "type": "faq",
            "category": "general",
            "conversation_context": conversation_context,
            "quick_actions": [
                {"text": "❓ View All FAQs", "message": "help"},
                {"text": "🏠 Main Menu", "message": "menu"}
            ]
        }

    def handle_general_query(self, message: str, conversation_context: Dict) -> Dict[str, Any]:
        """Handle general queries"""
        return {
            "success": True,
            "message": """❓ **I'm not sure how to help with that.**

**Here's what I can do:**

🛒 **Place Orders** - Say 'place order' or 'order chicken'
🔍 **Find Shops** - Say 'find shops' or 'shops in 600001'  
📦 **Track Orders** - Say 'track order' or 'my orders'
❓ **Answer Questions** - Ask about pickup, payment, timing

**What would you like to do?**""",
            "type": "general",
            "conversation_context": conversation_context
        }

    def handle_contact_query(self, conversation_context: Dict) -> Dict[str, Any]:
        """Handle contact and support information queries"""
        contact_message = """📞 **Contact & Support Information**

**🏢 Company Details:**
• **Name:** Time2Order
• **Service:** Local Shop Pre-ordering Platform
• **Hours:** 24/7 AI Support Available

**📧 Contact Methods:**
• **Email:** support@time2order.com
• **Website:** www.time2order.com
• **AI Assistant:** Available 24/7 (that's me! 🤖)

**🆘 Emergency Support:**
• For urgent order issues, contact shops directly
• Shop contact details available when you find shops
• Use "Track Order" feature for order-related queries

**💡 Quick Self-Service:**
• **Place Order:** Type `1` or `place order`
• **Find Shops:** Type `2` or `find shops`
• **Track Order:** Type `3` or `track order`
• **Get Help:** Type `4` or `help`

**Need immediate assistance? Just describe your issue and I'll help!**"""

        return {
            "success": True,
            "message": contact_message,
            "conversation_context": conversation_context,
            "quick_actions": [
                {"text": "📞 Call Shop Directly", "message": "find shops"},
                {"text": "📧 Email Support", "message": "help"},
                {"text": "🏠 Back to Menu", "message": "menu"},
                {"text": "📦 Track My Order", "message": "track order"}
            ]
        }

    def save_bot_response(self, session_id: str, message: str, metadata: Dict = None):
        """Save bot response to database"""
        try:
            self.db.save_chat_message(session_id, 'bot', message, metadata)
        except Exception as e:
            print(f"Error saving bot response: {e}")

    def create_response_with_history(self, message: str, success: bool = True, conversation_context: Dict = None, metadata: Dict = None) -> Dict[str, Any]:
        """Create response and save to chat history"""
        if conversation_context is None:
            conversation_context = {}
            
        # Save bot response to database
        session_id = conversation_context.get('session_id')
        if session_id:
            self.save_bot_response(session_id, message, metadata)
            
            # Update chat title if this is one of the first messages
            messages_count = len(conversation_context.get('messages', []))
            if messages_count <= 2:  # Update title based on early user messages
                user_messages = [msg.get('user', '') for msg in conversation_context.get('messages', []) if msg.get('user')]
                if user_messages:
                    first_user_message = user_messages[0]
                    if first_user_message and len(first_user_message.strip()) > 0:
                        self.db.update_chat_session_title(session_id, first_user_message)
        
        return {
            "success": success,
            "message": message,
            "conversation_context": conversation_context,
            "metadata": metadata
        }

    # Helper methods
    def extract_product_name(self, message: str) -> str:
        """Extract product name from message - enhanced for comprehensive grocery items"""
        message_lower = message.lower()
        
        # Comprehensive grocery product list
        products = [
            # Basic food items
            'chicken', 'rice', 'milk', 'bread', 'vegetables', 'fruits', 'meat', 'fish', 'oil', 'wheat', 'sugar', 'salt', 
            'onion', 'potato', 'tomato', 'eggs', 'egg', 'cheese', 'butter', 'yogurt', 'tea', 'coffee',
            
            # Personal care & hygiene
            'toothbrush', 'tooth brush', 'toothpaste', 'tooth paste', 'soap', 'shampoo', 'conditioner', 
            'body wash', 'face wash', 'moisturizer', 'deodorant', 'perfume', 'sanitary pads', 'tissues',
            'toilet paper', 'razor', 'shaving cream', 'hair oil', 'face cream', 'sunscreen', 'lotion',
            
            # Household items
            'detergent', 'washing powder', 'dish soap', 'floor cleaner', 'glass cleaner', 'toilet cleaner',
            'air freshener', 'phenyl', 'bleach', 'fabric softener', 'dish wash', 'liquid soap',
            
            # Spices & condiments
            'turmeric', 'chili powder', 'coriander', 'cumin', 'garam masala', 'black pepper', 'mustard seeds',
            'fennel seeds', 'cardamom', 'cinnamon', 'cloves', 'bay leaves', 'ginger', 'garlic', 'curry leaves',
            'mint leaves', 'coriander leaves', 'green chili', 'red chili', 'tamarind', 'coconut',
            
            # Vegetables
            'cabbage', 'cauliflower', 'brinjal', 'eggplant', 'okra', 'ladyfinger', 'beans', 'peas', 'carrot',
            'beetroot', 'radish', 'cucumber', 'bottle gourd', 'bitter gourd', 'pumpkin', 'drumstick',
            'spinach', 'fenugreek leaves', 'amaranth', 'lettuce', 'capsicum', 'bell pepper',
            
            # Fruits
            'apple', 'banana', 'orange', 'mango', 'grapes', 'pomegranate', 'watermelon', 'papaya',
            'pineapple', 'guava', 'lemon', 'lime', 'dates', 'figs', 'raisins', 'almonds',
            'cashews', 'walnuts', 'pistachios',
            
            # Dairy products
            'paneer', 'curd', 'buttermilk', 'cream', 'ghee', 'ice cream', 'cottage cheese',
            
            # Grains & pulses
            'wheat flour', 'rice flour', 'gram flour', 'corn flour', 'oats', 'quinoa', 'barley',
            'lentils', 'dal', 'moong dal', 'toor dal', 'chana dal', 'urad dal', 'masoor dal',
            'rajma', 'chickpeas', 'black gram', 'green gram', 'flour',
            
            # Beverages
            'soft drink', 'juice', 'energy drink', 'water bottle', 'coconut water', 'lassi',
            'cold drink', 'soda', 'beer', 'wine', 'whisky', 'rum', 'vodka',
            
            # Snacks & packaged foods
            'biscuits', 'cookies', 'chips', 'namkeen', 'mixture', 'noodles', 'pasta', 'sauce',
            'ketchup', 'jam', 'honey', 'peanut butter', 'pickle', 'papad', 'ready to eat',
            
            # Baby care
            'baby food', 'baby oil', 'baby powder', 'diapers', 'baby soap', 'baby shampoo',
            'feeding bottle', 'baby wipes',
            
            # Kitchen essentials
            'aluminum foil', 'plastic wrap', 'garbage bags', 'storage containers', 'lunch box',
            'water bottle', 'thermos', 'kitchen towel', 'napkins', 'paper plates', 'plastic spoons',
            
            # Medical/health
            'medicine', 'tablet', 'syrup', 'ointment', 'bandage', 'cotton', 'antiseptic',
            'thermometer', 'mask', 'sanitizer', 'hand wash', 'vitamins', 'protein powder',
            
            # Electronics/batteries
            'battery', 'batteries', 'charger', 'earphones', 'mobile cover', 'screen guard',
            
            # Stationery
            'pen', 'pencil', 'notebook', 'paper', 'eraser', 'sharpener', 'stapler', 'glue',
            
            # Pet care
            'pet food', 'dog food', 'cat food', 'bird food', 'fish food',
            
            # Cleaning supplies
            'broom', 'mop', 'bucket', 'scrubber', 'sponge', 'rubber gloves', 'dustpan',
            
            # Traditional items
            'mutton', 'beef', 'pork', 'spices'
        ]
        
        # Look for multiple products first
        found_products = []
        for product in products:
            if product in message_lower:
                found_products.append(product)
        
        # If multiple products found, return them as comma-separated
        if len(found_products) > 1:
            return ', '.join(found_products)
        elif found_products:
            return found_products[0]
        
        # Try to extract product after order keywords
        order_words = ['order', 'buy', 'want', 'need', 'get', 'purchase']
        words = message_lower.split()
        
        for i, word in enumerate(words):
            if word in order_words and i + 1 < len(words):
                next_word = words[i + 1]
                if len(next_word) > 2 and next_word not in ['a', 'an', 'the', 'some']:
                    return next_word
        
        # Special handling for compound words
        if 'tooth brush' in message_lower or 'toothbrush' in message_lower:
            return 'toothbrush'
        if 'tooth paste' in message_lower or 'toothpaste' in message_lower:
            return 'toothpaste'
        if 'body wash' in message_lower:
            return 'body wash'
        if 'face wash' in message_lower:
            return 'face wash'
        if 'hand wash' in message_lower:
            return 'hand wash'
        
        return None

    def extract_pincode(self, message: str) -> str:
        """Extract pincode from message"""
        
        
        # Look for 6-digit numbers
        matches = re.findall(r'\b\d{6}\b', message)
        return matches[0] if matches else None

    def extract_shop_name(self, message: str) -> str:
        """Extract shop name from message"""
        message_lower = message.lower()
        
        # Remove common words
        stop_words = ['find', 'shop', 'shops', 'store', 'stores', 'named', 'called', 'in', 'the', 'a', 'an']
        words = [word for word in message_lower.split() if word not in stop_words]
        
        # If we have remaining words, join them as shop name
        if words:
            return ' '.join(words)
        
        return None

    def extract_order_id(self, message: str) -> int:
        """Extract order ID from message"""
        
        
        # Look for numbers after "order" or "#"
        patterns = [r'order\s+(\d+)', r'#(\d+)', r'\b(\d+)\b']
        
        for pattern in patterns:
            matches = re.findall(pattern, message.lower())
            if matches:
                try:
                    return int(matches[0])
                except ValueError:
                    continue
        
        return None

    def parse_pickup_time(self, message: str) -> datetime:
        """Parse pickup time from natural language"""
        try:
            message_lower = message.lower().strip()
            now = datetime.now()
            
            # Handle relative times
            if 'today' in message_lower:
                base_date = now.date()
            elif 'tomorrow' in message_lower:
                base_date = (now + timedelta(days=1)).date()
            elif 'monday' in message_lower:
                days_ahead = 0 - now.weekday()
                if days_ahead <= 0:
                    days_ahead += 7
                base_date = (now + timedelta(days=days_ahead)).date()
            # Add more day parsing as needed
            else:
                base_date = now.date()
            
            # Extract time
        
            
            # Look for time patterns like "2pm", "14:30", "2:30pm"
            time_patterns = [
                r'(\d{1,2}):(\d{2})\s*(am|pm)?',
                r'(\d{1,2})\s*(am|pm)',
                r'(\d{1,2}):(\d{2})'
            ]
            
            for pattern in time_patterns:
                match = re.search(pattern, message_lower)
                if match:
                    if len(match.groups()) == 3:  # Hour:minute am/pm
                        hour, minute, ampm = match.groups()
                        hour, minute = int(hour), int(minute)
                        if ampm == 'pm' and hour != 12:
                            hour += 12
                        elif ampm == 'am' and hour == 12:
                            hour = 0
                    elif len(match.groups()) == 2 and match.groups()[1] in ['am', 'pm']:  # Hour am/pm
                        hour, ampm = match.groups()
                        hour, minute = int(hour), 0
                        if ampm == 'pm' and hour != 12:
                            hour += 12
                        elif ampm == 'am' and hour == 12:
                            hour = 0
                    else:  # 24-hour format
                        hour, minute = int(match.groups()[0]), int(match.groups()[1])
                    
                    return datetime.combine(base_date, datetime.min.time().replace(hour=hour, minute=minute))
            
            # Try parsing full datetime string
            try:
                return datetime.fromisoformat(message.replace('T', ' '))
            except:
                pass
            
            return None
            
        except Exception as e:
            print(f"Error parsing pickup time: {e}")
            return None







    def get_user_pincode(self, user_id: int) -> str:
        """Get user's pincode"""
        try:
            print(f"Fetching pincode for user {user_id}")
            user = self.db.get_user_pincode(user_id)
            return user
        except:
            return '632009'

    def find_shops_with_product(self, product_name: str, user_pincode: str) -> List[Dict]:
        """Find shops that have the specified product - ONLY in user's pincode"""
        try:
            shops_with_products = []
            
            # ONLY search in user's pincode
            if not user_pincode:
                print("No user pincode provided")
                return []
            
            print(f"Searching for '{product_name}' in pincode: {user_pincode}")
            
            # Get shops ONLY from user's pincode
            shops = self.db.get_shops_by_pincode(user_pincode)
            print(f"Found {len(shops)} shops in pincode {user_pincode}")
            
            # Handle multiple products if comma-separated
            product_names = [p.strip() for p in product_name.split(',')]
            
            for shop in shops:
                shop_products = []
                
                # Search for each product in this shop
                for prod_name in product_names:
                    products = self.db.search_products_by_name(prod_name, shop_id=shop['id'])
                    shop_products.extend(products)
                
                # Only include shop if it has at least one of the requested products
                if shop_products:
                    shops_with_products.append({
                        'shop': shop,
                        'products': shop_products,
                        'pincode': user_pincode,
                        'product_count': len(shop_products)
                    })
            
            # Sort by shop status (online first) and number of matching products
            shops_with_products.sort(key=lambda x: (
                x['shop'].get('shop_status', 'Offline') != 'Online',
                -x['product_count']
            ))
            
            print(f"Found {len(shops_with_products)} shops with products")
            return shops_with_products
            
        except Exception as e:
            print(f"Error in find_shops_with_product: {e}")
            return []
            return []

    def create_order_in_database(self, user_id: int, shop_id: int, product_id: int, 
                                pickup_time: str, total_amount: float) -> int:
        """Create order in database"""
        try:
            # Convert ISO string back to datetime
            pickup_datetime = datetime.fromisoformat(pickup_time)
            pickup_formatted = pickup_datetime.strftime('%Y-%m-%d %H:%M:%S')
            
            # Create order in database
            order_id = self.db.insert_order(
                user_id=user_id,
                shop_id=shop_id,
                picking_time=pickup_formatted,
                total_price=total_amount,
                remark='AI Chat Order'
            )
            
            if order_id:
                # Create order item
                success = self.db.insert_order_item(
                    order_id=order_id,
                    shop_id=shop_id,
                    product_id=product_id,
                    quantity=1,
                    price=total_amount
                )
                
                if success:
                    return order_id
            
            return None
            
        except Exception as e:
            print(f"Error creating order in database: {e}")
            return None

    def preprocess_message(self, message: str) -> str:
        """Preprocess message to handle case, typos, and common variations"""
        # Convert to lowercase for processing
        processed = message.lower().strip()
        
        # Common typo corrections
        typo_corrections = {
            'plase': 'place',
            'oder': 'order',
            'orer': 'order',
            'ordor': 'order',
            'finde': 'find',
            'shope': 'shop',
            # Removed 'shops': 'shop' to preserve plural form
            'trake': 'track',
            'trac': 'track',
            'helpe': 'help',
            'suport': 'support',
            'contac': 'contact',
            'pickup': 'order',
            'paymnt': 'payment',
            'cancle': 'cancel',
            'cansel': 'cancel',
            'chiken': 'chicken',
            'chicke': 'chicken',
            'vegitables': 'vegetables',
            'vegies': 'vegetables',
            'fruts': 'fruits',
            'pincode': 'pincode'
        }
        
        # Apply corrections
        words = processed.split()
        corrected_words = []
        for word in words:
            # Remove common punctuation for matching
            clean_word = word.strip('.,!?')
            if clean_word in typo_corrections:
                corrected_words.append(typo_corrections[clean_word])
            else:
                corrected_words.append(word)
        
        return ' '.join(corrected_words)

    def send_order_confirmation_emails(self, order_id: int, user_id: int, shop: Dict, product: Dict, pickup_time: str) -> bool:
        """Send order confirmation emails to both user and shop owner"""
        if not self.mail:
            print("Mail instance not available")
            return False
            
        try:
            # Get user details
            user = self.db.get_user_by_id(user_id)
            if not user:
                print(f"User not found: {user_id}")
                return False
            
            # Format pickup time
            try:
                pickup_dt = datetime.fromisoformat(pickup_time)
                formatted_pickup = pickup_dt.strftime('%d %B %Y at %I:%M %p')
            except:
                formatted_pickup = "As scheduled"
            
            # Email content for user
            user_subject = f"Order Confirmation - Time2Order #{order_id}"
            user_body = f"""
Dear {user.get('name', 'Customer')},

Thank you for your order! Here are the details:

ORDER DETAILS:
Order ID: #{order_id}
Product: {product['product_name']}
Quantity: 1
Price: ₹{product['product_price']}
Total Amount: ₹{product['product_price']}

SHOP DETAILS:
Shop Name: {shop['shop_name']}
Owner: {shop['shop_owner_name']}
Address: {shop['shop_address']}
Contact: {shop['mobile_number']}

PICKUP INFORMATION:
Pickup Time: {formatted_pickup}

IMPORTANT NOTES:
• Please arrive at the scheduled pickup time
• Carry a valid ID for verification
• Payment will be collected at pickup
• The shop will contact you for confirmation

Thank you for choosing Time2Order!

Best regards,
Time2Order Team
            """
            
            # Email content for shop owner
            shop_subject = f"New Order Received - Time2Order #{order_id}"
            shop_body = f"""
Dear {shop['shop_owner_name']},

You have received a new order through Time2Order!

ORDER DETAILS:
Order ID: #{order_id}
Product: {product['product_name']}
Quantity: 1
Price: ₹{product['product_price']}
Total Amount: ₹{product['product_price']}

CUSTOMER DETAILS:
Name: {user.get('name', 'N/A')}
Phone: {user.get('phone_number', 'N/A')}
Address: {user.get('address', 'N/A')}
Email: {user.get('email', 'N/A')}

PICKUP INFORMATION:
Scheduled Time: {formatted_pickup}

ACTION REQUIRED:
1. Prepare the order for pickup
2. Contact the customer to confirm availability
3. Ensure the product is ready at pickup time

Customer Contact: {user.get('phone_number', 'N/A')}

Thank you for partnering with Time2Order!

Best regards,
Time2Order Team
            """
            
            # Import Message here to avoid circular imports
            from flask_mail import Message
            
            # Send email to user
            user_msg = Message(
                subject=user_subject,
                recipients=[user['email']],
                body=user_body
            )
            self.mail.send(user_msg)
            
            # Send email to shop owner
            shop_msg = Message(
                subject=shop_subject,
                recipients=[shop['email']],
                body=shop_body
            )
            self.mail.send(shop_msg)
            
            print(f"Order confirmation emails sent for order {order_id}")
            return True
            
        except Exception as e:
            print(f"Error sending order confirmation emails: {e}")
            return False

    def start_complaint_flow(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Direct users to contact page for filing complaints"""
        try:
            if user_id:
                # User is logged in - redirect to contact page for complaint filing
                return {
                    "success": True,
                    "message": "🎫 **File a Complaint**\n\nI'll redirect you to our dedicated complaint support system where you can:\n\n✅ **Chat with live support agents**\n✅ **Upload images and documents**\n✅ **Track your complaint status**\n✅ **Get real-time updates**\n\nUse the buttons below to access our complaint system or other services.",
                    "type": "complaint_redirect",
                    "conversation_context": conversation_context,
                    "redirect_url": "/contact",
                    "redirect_text": "Open Complaint System",
                    "quick_actions": [
                        {"text": "🎫 Open Complaint Chat", "url": "/contact"},
                        {"text": "🏪 Find Shops", "action": "find_shops"},
                        {"text": "📦 Track Orders", "action": "track_orders"}
                    ]
                }
            else:
                # User not logged in - redirect to login first
                return {
                    "success": True,
                    "message": "🔐 **Login Required**\n\nTo file a complaint and access our support system, please log in to your account first.\n\nAfter logging in, you'll be able to:\n• File complaints with our support team\n• Upload images and evidence\n• Track complaint status\n• Get real-time support",
                    "type": "login_required",
                    "conversation_context": conversation_context,
                    "quick_actions": [
                        {"text": "🔐 Login Now", "url": "/login"},
                        {"text": "🏪 Find Shops", "action": "find_shops"}
                    ]
                }
                
        except Exception as e:
            print(f"Error starting complaint flow: {e}")
            return {
                "success": False,
                "message": "Sorry, I'm having trouble accessing the complaint system. Please try again or contact support directly.",
                "conversation_context": conversation_context,
                "quick_actions": [
                    {"text": "🔄 Try Again", "action": "complaint"},
                    {"text": "🏪 Find Shops", "action": "find_shops"}
                ]
            }

    def handle_complaint_status(self, message: str, user_id: int, conversation_context: Dict) -> Dict[str, Any]:
        """Handle complaint status queries - redirect to contact page"""
        try:
            if user_id:
                return {
                    "success": True,
                    "message": "📋 **Check Your Complaint Status**\n\nTo view and manage your complaints, please visit our dedicated contact portal where you can:\n\n✅ **View all your complaints**\n✅ **Check status updates**\n✅ **Chat with support team**\n✅ **Upload additional evidence**\n\nClick below to access your complaints:",
                    "type": "complaint_status_redirect",
                    "conversation_context": conversation_context,
                    "quick_actions": [
                        {"text": "📋 View My Complaints", "url": "/contact"},
                        {"text": "🎫 File New Complaint", "url": "/contact"},
                        {"text": "🏪 Find Shops", "action": "find_shops"}
                    ]
                }
            else:
                return {
                    "success": True,
                    "message": "🔐 **Login Required**\n\nTo check your complaint status, please log in to your account first.",
                    "type": "login_required",
                    "conversation_context": conversation_context,
                    "quick_actions": [
                        {"text": "🔐 Login Now", "url": "/login"},
                        {"text": "🏪 Find Shops", "action": "find_shops"}
                    ]
                }
        except Exception as e:
            print(f"Error handling complaint status: {e}")
            return {
                "success": False,
                "message": "Sorry, I'm having trouble accessing complaint information. Please try again.",
                "conversation_context": conversation_context
            }

